import hashlib
import hmac
import os
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row

try:
    import bcrypt
except ImportError:
    bcrypt = None

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
ADMIN_USERNAME = (os.getenv("ADMIN_USERNAME") or "hacker_boyz_99").strip().lower()

router = APIRouter(prefix="/api", tags=["auth-posts"])


def get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def init_auth_posts_tables():
    if not DATABASE_URL:
        return
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                verified BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;")
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS verified BOOLEAN NOT NULL DEFAULT FALSE;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_id_desc ON posts(id DESC);")
        conn.commit()


class AuthPayload(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class PostCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


def _extract_token(request: Request) -> str:
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.cookies.get("jarvesh_token") or "").strip()


def get_current_user(request: Request):
    token = _extract_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")

    with get_conn() as conn:
        user = conn.execute(
            """
            SELECT u.id, u.username, COALESCE(u.verified, FALSE) AS verified
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = %s
            LIMIT 1
            """,
            (token,),
        ).fetchone()

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    return dict(user)


def _is_admin(user: dict) -> bool:
    return bool(ADMIN_USERNAME and (user.get("username") or "").strip().lower() == ADMIN_USERNAME)


def _get_user_columns(conn) -> set[str]:
    rows = conn.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'users'
        """
    ).fetchall()
    return {r["column_name"] for r in rows}


def _verify_stored_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    stored = stored.strip()

    if stored.startswith(("$2a$", "$2b$", "$2y$")):
        if bcrypt is None:
            return False
        try:
            return bcrypt.checkpw(password.encode(), stored.encode())
        except Exception:
            return False

    if "$" in stored:
        salt, expected = stored.split("$", 1)
        if salt and expected:
            actual = _hash_password(password, salt)
            return hmac.compare_digest(actual, expected)

    sha256_hex = hashlib.sha256(password.encode()).hexdigest()
    return hmac.compare_digest(stored, sha256_hex) or hmac.compare_digest(stored, password)


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: AuthPayload):
    username = payload.username.strip().lower()
    if len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="Password kam se kam 4 characters ka hona chahiye")

    salt = secrets.token_hex(16)
    pw_hash = f"{salt}${_hash_password(payload.password, salt)}"
    token = secrets.token_urlsafe(32)
    is_admin = username == ADMIN_USERNAME

    with get_conn() as conn:
        cols = _get_user_columns(conn)
        existing = conn.execute(
            "SELECT id FROM users WHERE LOWER(TRIM(username)) = %s LIMIT 1",
            (username,),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Username already exists")

        if "password" in cols:
            user = conn.execute(
                """
                INSERT INTO users (username, password, password_hash, verified)
                VALUES (%s, %s, %s, %s)
                RETURNING id, username, COALESCE(verified, FALSE) AS verified
                """,
                (username, pw_hash, pw_hash, is_admin),
            ).fetchone()
        else:
            user = conn.execute(
                """
                INSERT INTO users (username, password_hash, verified)
                VALUES (%s, %s, %s)
                RETURNING id, username, COALESCE(verified, FALSE) AS verified
                """,
                (username, pw_hash, is_admin),
            ).fetchone()

        conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
        conn.commit()

    return {"token": token, "user": dict(user), "is_admin": is_admin}


@router.post("/login")
def login(payload: AuthPayload):
    username = payload.username.strip().lower()

    with get_conn() as conn:
        cols = _get_user_columns(conn)
        select_cols = ["id", "username", "COALESCE(verified, FALSE) AS verified"]
        if "password_hash" in cols:
            select_cols.append("password_hash")
        if "password" in cols:
            select_cols.append("password")

        user = conn.execute(
            f"SELECT {', '.join(select_cols)} FROM users WHERE LOWER(TRIM(username)) = %s LIMIT 1",
            (username,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=401, detail="User nahi mila — pehle signup karo")

        stored = user.get("password_hash") or user.get("password")
        if not stored:
            raise HTTPException(
                status_code=401,
                detail="Is account ka password DB mein set nahi hai — naya signup ya reset karo",
            )

        if not _verify_stored_password(payload.password, stored):
            raise HTTPException(status_code=401, detail="Password galat hai")

        is_admin = (user["username"] or "").strip().lower() == ADMIN_USERNAME
        if is_admin and not user.get("verified"):
            conn.execute("UPDATE users SET verified = TRUE WHERE id = %s", (user["id"],))
            user["verified"] = True

        if "password_hash" in cols and not user.get("password_hash"):
            salt = secrets.token_hex(16)
            upgraded_hash = f"{salt}${_hash_password(payload.password, salt)}"
            conn.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (upgraded_hash, user["id"]),
            )

        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
        conn.commit()

    return {
        "token": token,
        "user": {"id": user["id"], "username": user["username"], "verified": bool(user["verified"])},
        "is_admin": is_admin,
    }


@router.get("/me")
def me(user=Depends(get_current_user)):
    return {**user, "is_admin": _is_admin(user)}


@router.get("/posts")
def get_posts(user=Depends(get_current_user)):
    uid = user["id"]
    admin = _is_admin(user)
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                p.id,
                p.user_id,
                p.content,
                TO_CHAR(p.created_at, 'DD Mon HH24:MI') AS created_at,
                u.username,
                COALESCE(u.verified, FALSE) AS verified
            FROM posts p
            JOIN users u ON u.id = p.user_id
            ORDER BY p.id DESC
            LIMIT 100
            """
        ).fetchall()

    posts = [
        {
            **dict(r),
            "verified": bool(r["verified"]),
            "can_delete": bool(admin or r["user_id"] == uid),
        }
        for r in rows
    ]
    return {"posts": posts, "current_user": user["username"], "is_admin": admin}


@router.post("/posts", status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, user=Depends(get_current_user)):
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Post cannot be empty")

    with get_conn() as conn:
        row = conn.execute(
            """
            INSERT INTO posts (user_id, content)
            VALUES (%s, %s)
            RETURNING id, user_id, content, TO_CHAR(created_at, 'DD Mon HH24:MI') AS created_at
            """,
            (user["id"], content),
        ).fetchone()
        conn.commit()

    return {
        "post": {
            **dict(row),
            "username": user["username"],
            "verified": bool(user["verified"]),
            "can_delete": True,
        }
    }


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, user=Depends(get_current_user)):
    admin = _is_admin(user)
    with get_conn() as conn:
        row = conn.execute("SELECT id, user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Post not found")
        if not (admin or row["user_id"] == user["id"]):
            raise HTTPException(status_code=403, detail="Not allowed")
        conn.execute("DELETE FROM posts WHERE id = %s", (post_id,))
        conn.commit()
    return {"deleted": True, "id": post_id}
