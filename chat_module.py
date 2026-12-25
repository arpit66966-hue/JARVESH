import hashlib
import hmac
import os
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row

try:
    import bcrypt
except ImportError:
    bcrypt = None

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
ADMIN_USERNAME = (os.getenv("ADMIN_USERNAME") or "hacker_boyz_99").strip().lower()
COOKIE_NAME = "jarvesh_token"

router = APIRouter(prefix="/api", tags=["jarvesh"])


def get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def _make_password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    return f"{salt}${_hash_password(password, salt)}"


def _verify_stored_password(password: str, stored: Optional[str]) -> bool:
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


def _get_user_columns(conn) -> set[str]:
    rows = conn.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'users'
        """
    ).fetchall()
    return {r["column_name"] for r in rows}


def init_db():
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
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS display_name TEXT;")

        # Purane schema ke extra columns (jaise display_name, pw_salt, password)
        # agar NOT NULL hain to unhe nullable kar dein, taaki signup fail na ho.
        conn.execute(
            """
            DO $$
            DECLARE r record;
            BEGIN
                FOR r IN
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'users'
                      AND is_nullable = 'NO'
                      AND column_name NOT IN ('id', 'username', 'password_hash', 'verified', 'created_at')
                LOOP
                    EXECUTE format('ALTER TABLE users ALTER COLUMN %I DROP NOT NULL', r.column_name);
                END LOOP;
            END $$;
            """
        )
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id SERIAL PRIMARY KEY,
                sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_id_desc ON posts(id DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_id_desc ON messages(id DESC);")
        conn.commit()


def init_auth_posts_tables():
    init_db()


class AuthPayload(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class PostCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


def _is_admin_username(username: Optional[str]) -> bool:
    return bool(ADMIN_USERNAME and (username or "").strip().lower() == ADMIN_USERNAME)


def _extract_token(request: Request) -> str:
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.cookies.get(COOKIE_NAME) or "").strip()


def _set_auth_cookie(response: Response, token: str):
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
    )


def get_current_user(request: Request) -> dict:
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


@router.get("/health")
def health():
    return {"status": "ok", "db_configured": bool(DATABASE_URL)}


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: AuthPayload, response: Response):
    username = payload.username.strip().lower()
    if len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="Password kam se kam 4 characters ka hona chahiye")

    pw_hash = _make_password_hash(payload.password)
    token = secrets.token_urlsafe(32)
    is_admin = _is_admin_username(username)

    with get_conn() as conn:
        cols = _get_user_columns(conn)
        existing = conn.execute(
            "SELECT id FROM users WHERE LOWER(TRIM(username)) = %s LIMIT 1",
            (username,),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Username already exists")

        insert_cols = ["username", "display_name", "password_hash", "verified"]
        insert_vals = [username, username, pw_hash, is_admin]

        if "password" in cols:
            insert_cols.insert(3, "password")
            insert_vals.insert(3, pw_hash)

        placeholders = ", ".join(["%s"] * len(insert_cols))
        user = conn.execute(
            f"""
            INSERT INTO users ({', '.join(insert_cols)})
            VALUES ({placeholders})
            RETURNING id, username, COALESCE(verified, FALSE) AS verified
            """,
            tuple(insert_vals),
        ).fetchone()

        conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
        conn.commit()

    _set_auth_cookie(response, token)
    return {
        "token": token,
        "user": {"id": user["id"], "username": user["username"], "verified": bool(user["verified"])},
        "is_admin": is_admin,
    }


@router.post("/login")
def login(payload: AuthPayload, response: Response):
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
                detail="Is account ka password DB mein set nahi hai — signup ya reset karo",
            )

        if not _verify_stored_password(payload.password, stored):
            raise HTTPException(status_code=401, detail="Password galat hai")

        is_admin = _is_admin_username(user["username"])
        verified = bool(user["verified"]) or is_admin
        if verified and not bool(user["verified"]):
            conn.execute("UPDATE users SET verified = TRUE WHERE id = %s", (user["id"],))

        if "password_hash" in cols and not user.get("password_hash"):
            upgraded_hash = _make_password_hash(payload.password)
            conn.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (upgraded_hash, user["id"]),
            )

        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
        conn.commit()

    _set_auth_cookie(response, token)
    return {
        "token": token,
        "user": {"id": user["id"], "username": user["username"], "verified": verified},
        "is_admin": is_admin,
    }


@router.post("/logout")
def logout(request: Request, response: Response):
    token = _extract_token(request)
    if token:
        with get_conn() as conn:
            conn.execute("DELETE FROM sessions WHERE token = %s", (token,))
            conn.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"logged_out": True}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    is_admin = _is_admin_username(user["username"])
    return {**user, "verified": bool(user["verified"]) or is_admin, "is_admin": is_admin}


@router.get("/posts")
def get_posts(user: dict = Depends(get_current_user)):
    uid = user["id"]
    admin = _is_admin_username(user["username"])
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

    posts = []
    for r in rows:
        row = dict(r)
        is_author_admin = _is_admin_username(row["username"])
        posts.append(
            {
                **row,
                "verified": bool(row["verified"]) or is_author_admin,
                "can_delete": bool(admin or row["user_id"] == uid),
            }
        )
    return {"posts": posts, "current_user": user["username"], "is_admin": admin}


@router.post("/posts", status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, user: dict = Depends(get_current_user)):
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Post cannot be empty")

    admin = _is_admin_username(user["username"])
    verified = bool(user["verified"]) or admin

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
            "verified": verified,
            "can_delete": True,
        }
    }


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, user: dict = Depends(get_current_user)):
    admin = _is_admin_username(user["username"])
    with get_conn() as conn:
        row = conn.execute("SELECT id, user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Post not found")
        if not (admin or row["user_id"] == user["id"]):
            raise HTTPException(status_code=403, detail="Not allowed")
        conn.execute("DELETE FROM posts WHERE id = %s", (post_id,))
        conn.commit()
    return {"deleted": True, "id": post_id}


@router.get("/messages")
def get_messages(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                m.id,
                m.sender_id,
                m.content,
                TO_CHAR(m.created_at, 'DD Mon HH24:MI') AS created_at,
                u.username,
                COALESCE(u.verified, FALSE) AS verified
            FROM messages m
            JOIN users u ON u.id = m.sender_id
            ORDER BY m.id DESC
            LIMIT 100
            """
        ).fetchall()

    msgs = []
    for r in reversed(rows):
        row = dict(r)
        row["verified"] = bool(row["verified"]) or _is_admin_username(row["username"])
        msgs.append(row)
    return {"messages": msgs}


@router.post("/messages", status_code=status.HTTP_201_CREATED)
def send_message(payload: MessageCreate, user: dict = Depends(get_current_user)):
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    with get_conn() as conn:
        row = conn.execute(
            """
            INSERT INTO messages (sender_id, content)
            VALUES (%s, %s)
            RETURNING id, sender_id, content, TO_CHAR(created_at, 'DD Mon HH24:MI') AS created_at
            """,
            (user["id"], content),
        ).fetchone()
        conn.commit()

    return {
        "message": {
            **dict(row),
            "username": user["username"],
            "verified": bool(user["verified"]) or _is_admin_username(user["username"]),
        }
    }
