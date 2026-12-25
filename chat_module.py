import hashlib
import hmac
import json
import os
import secrets
from typing import Optional

from fastapi import (
    APIRouter, Depends, HTTPException, Query, Request, Response,
    WebSocket, WebSocketDisconnect, status,
)
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row

try:
    import bcrypt
except ImportError:
    bcrypt = None

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
COOKIE_NAME = "jarvesh_token"
CROSS_SITE_COOKIE = (os.getenv("CROSS_SITE_COOKIE") or "").strip().lower() in {"1", "true", "yes"}
MAX_TEXT = 1000
MAX_POST_IMAGE = 1_500_000
MAX_DM_IMAGE = 1_200_000
MAX_AVATAR = 400_000
ALLOWED_SIGNAL_TYPES = {"offer", "answer", "candidate", "decline", "end"}

router = APIRouter(prefix="/api", tags=["jarvesh"])
ws_clients: dict[int, set] = {}

USER_COLS = (
    "u.id, u.username, COALESCE(u.display_name, u.username) AS display_name, "
    "COALESCE(u.bio, '') AS bio, u.avatar, COALESCE(u.verified, FALSE) AS verified"
)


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
            return hmac.compare_digest(_hash_password(password, salt), expected)
    sha256_hex = hashlib.sha256(password.encode()).hexdigest()
    return hmac.compare_digest(stored, sha256_hex) or hmac.compare_digest(stored, password)


def _get_user_columns(conn) -> set:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'users'"
    ).fetchall()
    return {r["column_name"] for r in rows}


def _clean_image(img: Optional[str], max_len: int) -> Optional[str]:
    if img is None:
        return None
    s = img.strip()
    if not s:
        return None
    if len(s) > max_len:
        raise HTTPException(status_code=400, detail="Image size bahut zyada hai")
    if not s.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="Sirf image file allowed hai")
    return s


def init_db():
    if not DATABASE_URL:
        return
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                verified BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL DEFAULT '',
                image TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS follows (
                follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                following_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (follower_id, following_id),
                CHECK (follower_id <> following_id)
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS post_likes (
                post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (post_id, user_id)
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS comments (
                id SERIAL PRIMARY KEY,
                post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                actor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                kind TEXT NOT NULL,
                ref_id INTEGER,
                is_read BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dms (
                id SERIAL PRIMARY KEY,
                sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL DEFAULT '',
                image TEXT NULL,
                reply_to_id INTEGER NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                read_at TIMESTAMP NULL
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id SERIAL PRIMARY KEY,
                sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")

        for stmt in [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS verified BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS display_name TEXT",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS bio TEXT",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar TEXT",
            "ALTER TABLE posts ADD COLUMN IF NOT EXISTS user_id INTEGER",
            "ALTER TABLE posts ADD COLUMN IF NOT EXISTS content TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE posts ADD COLUMN IF NOT EXISTS image TEXT",
            "ALTER TABLE posts ALTER COLUMN content DROP NOT NULL",
            "ALTER TABLE follows ADD COLUMN IF NOT EXISTS follower_id INTEGER",
            "ALTER TABLE follows ADD COLUMN IF NOT EXISTS following_id INTEGER",
            "ALTER TABLE follows ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS actor_id INTEGER",
            "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS kind TEXT",
            "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS ref_id INTEGER",
            "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS is_read BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE dms ADD COLUMN IF NOT EXISTS image TEXT NULL",
            "ALTER TABLE dms ADD COLUMN IF NOT EXISTS reply_to_id INTEGER NULL",
            "ALTER TABLE dms ADD COLUMN IF NOT EXISTS read_at TIMESTAMP NULL",
            "ALTER TABLE dms ALTER COLUMN content SET DEFAULT ''",
        ]:
            conn.execute(stmt)

        conn.execute("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'posts' AND column_name = 'author_id'
                ) THEN
                    EXECUTE 'UPDATE posts SET user_id = author_id WHERE user_id IS NULL';
                    BEGIN
                        EXECUTE 'ALTER TABLE posts ALTER COLUMN author_id DROP NOT NULL';
                    EXCEPTION WHEN OTHERS THEN
                        NULL;
                    END;
                END IF;
            END $$;
        """)

        conn.execute("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'follows' AND column_name = 'followee_id'
                ) THEN
                    EXECUTE 'UPDATE follows SET following_id = followee_id WHERE following_id IS NULL';
                    BEGIN
                        EXECUTE 'ALTER TABLE follows ALTER COLUMN followee_id DROP NOT NULL';
                    EXCEPTION WHEN OTHERS THEN
                        NULL;
                    END;
                END IF;
            END $$;
        """)

        conn.execute("""
            DO $$
            DECLARE r record;
            BEGIN
                FOR r IN
                    SELECT column_name FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'users'
                      AND is_nullable = 'NO'
                      AND column_name NOT IN ('id', 'username', 'password_hash', 'verified', 'created_at')
                LOOP
                    BEGIN
                        EXECUTE format('ALTER TABLE users ALTER COLUMN %I DROP NOT NULL', r.column_name);
                    EXCEPTION WHEN OTHERS THEN
                        NULL;
                    END;
                END LOOP;
            END $$;
        """)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_id_desc ON posts(id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_user_id ON posts(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dms_sender ON dms(sender_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dms_recipient ON dms(recipient_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, id)")
        conn.commit()


def init_auth_posts_tables():
    init_db()


class AuthPayload(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class PostCreate(BaseModel):
    content: str = Field("", max_length=MAX_TEXT)
    image: Optional[str] = Field(None, max_length=MAX_POST_IMAGE)


class TextPayload(BaseModel):
    content: Optional[str] = Field(None, max_length=MAX_TEXT)
    body: Optional[str] = Field(None, max_length=MAX_TEXT)
    image: Optional[str] = Field(None, max_length=MAX_DM_IMAGE)
    reply_to_id: Optional[int] = None


class DmEditPayload(BaseModel):
    content: str = Field(..., min_length=1, max_length=MAX_TEXT)


class SignalPayload(BaseModel):
    to: str = Field(..., min_length=2, max_length=40)
    kind: str = Field(..., min_length=2, max_length=20)
    data: Optional[dict] = None


class ProfileUpdate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=40)
    bio: Optional[str] = Field(None, max_length=160)
    avatar: Optional[str] = Field(None, max_length=MAX_AVATAR)


def _verified(row) -> dict:
    d = dict(row)
    d["verified"] = bool(d.get("verified"))
    return d


def _extract_token(request: Request) -> str:
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.cookies.get(COOKIE_NAME) or "").strip()


def _set_auth_cookie(response: Response, token: str):
    if CROSS_SITE_COOKIE:
        response.set_cookie(key=COOKIE_NAME, value=token, httponly=True, samesite="none", secure=True, path="/")
    else:
        response.set_cookie(key=COOKIE_NAME, value=token, httponly=True, samesite="lax", path="/")


def _user_from_token(token: str) -> Optional[dict]:
    if not token:
        return None
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, COALESCE(u.display_name, u.username) AS display_name,
                   COALESCE(u.verified, FALSE) AS verified
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token = %s LIMIT 1
            """,
            (token,),
        ).fetchone()
    return _verified(row) if row else None


def get_current_user(request: Request) -> dict:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Login required")
    user = _user_from_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid session")
    return user


def _get_user(conn, username: str) -> Optional[dict]:
    row = conn.execute(
        f"SELECT {USER_COLS} FROM users u WHERE LOWER(TRIM(u.username)) = %s LIMIT 1",
        ((username or "").strip().lower(),),
    ).fetchone()
    return _verified(row) if row else None


def _notify(conn, user_id: int, actor_id: int, kind: str, ref_id: Optional[int] = None):
    if user_id == actor_id:
        return
    conn.execute(
        "INSERT INTO notifications (user_id, actor_id, kind, ref_id) VALUES (%s, %s, %s, %s)",
        (user_id, actor_id, kind, ref_id),
    )


POST_SQL = """
SELECT p.id, p.user_id, COALESCE(p.content, '') AS content, p.image,
       TO_CHAR(p.created_at, 'DD Mon HH24:MI') AS created_at,
       u.username, COALESCE(u.display_name, u.username) AS display_name, u.avatar,
       COALESCE(u.verified, FALSE) AS verified,
       (SELECT COUNT(*) FROM post_likes pl WHERE pl.post_id = p.id) AS like_count,
       (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count,
       EXISTS (SELECT 1 FROM post_likes pl WHERE pl.post_id = p.id AND pl.user_id = %s) AS liked_by_me
FROM posts p
JOIN users u ON u.id = p.user_id
{where}
ORDER BY p.id DESC
LIMIT 100
"""


def _fetch_posts(conn, viewer_id: int, where: str = "", params: tuple = ()) -> list:
    rows = conn.execute(POST_SQL.format(where=where), (viewer_id, *params)).fetchall()
    out = []
    for r in rows:
        d = _verified(r)
        d["can_delete"] = d["user_id"] == viewer_id
        out.append(d)
    return out


@router.get("/health")
def health():
    return {"status": "ok", "db_configured": bool(DATABASE_URL)}


@router.post("/signup", status_code=201)
def signup(payload: AuthPayload, response: Response):
    username = payload.username.strip().lower()
    if len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="Password kam se kam 4 characters ka hona chahiye")
    pw_hash = _make_password_hash(payload.password)
    token = secrets.token_urlsafe(32)
    with get_conn() as conn:
        cols = _get_user_columns(conn)
        if conn.execute("SELECT id FROM users WHERE LOWER(TRIM(username)) = %s LIMIT 1", (username,)).fetchone():
            raise HTTPException(status_code=409, detail="Username already exists")
        insert_cols = ["username", "display_name", "password_hash", "verified"]
        insert_vals = [username, username, pw_hash, False]
        if "password" in cols:
            insert_cols.insert(3, "password")
            insert_vals.insert(3, pw_hash)
        user = conn.execute(
            f"INSERT INTO users ({', '.join(insert_cols)}) "
            f"VALUES ({', '.join(['%s'] * len(insert_cols))}) RETURNING id, username, COALESCE(verified, FALSE) AS verified",
            tuple(insert_vals),
        ).fetchone()
        conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
        conn.commit()
    _set_auth_cookie(response, token)
    return {
        "token": token,
        "user": {"id": user["id"], "username": user["username"], "verified": bool(user["verified"])},
    }


@router.post("/login")
def login(payload: AuthPayload, response: Response):
    username = payload.username.strip().lower()
    with get_conn() as conn:
        cols = _get_user_columns(conn)
        select_cols = ["id", "username"]
        if "verified" in cols:
            select_cols.append("COALESCE(verified, FALSE) AS verified")
        if "password_hash" in cols:
            select_cols.append("password_hash")
        if "password" in cols:
            select_cols.append("password")
        user = conn.execute(
            f"SELECT {', '.join(select_cols)} FROM users WHERE LOWER(TRIM(username)) = %s LIMIT 1",
            (username,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=401, detail="User nahi mila, pehle signup karo")
        stored = (user.get("password_hash") or user.get("password") or "").strip()
        if not stored:
            raise HTTPException(status_code=401, detail="Is account ka password DB mein set nahi hai")
        if not _verify_stored_password(payload.password, stored):
            raise HTTPException(status_code=401, detail="Password galat hai")
        if "password_hash" in cols and not user.get("password_hash"):
            conn.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (_make_password_hash(payload.password), user["id"]),
            )
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
        conn.commit()
    _set_auth_cookie(response, token)
    return {
        "token": token,
        "user": {"id": user["id"], "username": user["username"], "verified": bool(user.get("verified"))},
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
    with get_conn() as conn:
        return _get_user(conn, user["username"])


@router.get("/users/{username}")
def get_profile(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        tid = target["id"]
        counts = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM follows WHERE following_id = %s) AS followers,
                (SELECT COUNT(*) FROM follows WHERE follower_id = %s) AS following,
                (SELECT COUNT(*) FROM posts WHERE user_id = %s) AS posts,
                EXISTS (SELECT 1 FROM follows WHERE follower_id = %s AND following_id = %s) AS is_following
            """,
            (tid, tid, tid, user["id"], tid),
        ).fetchone()
    return {**target, **dict(counts), "is_me": tid == user["id"]}


@router.get("/users/{username}/posts")
def user_posts(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        posts = _fetch_posts(conn, user["id"], "WHERE p.user_id = %s", (target["id"],))
    return {"posts": posts}


@router.put("/profile")
def update_profile(payload: ProfileUpdate, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        if payload.display_name is not None:
            name = payload.display_name.strip() or user["username"]
            conn.execute("UPDATE users SET display_name = %s WHERE id = %s", (name, user["id"]))
        if payload.bio is not None:
            conn.execute("UPDATE users SET bio = %s WHERE id = %s", (payload.bio.strip(), user["id"]))
        if payload.avatar is not None:
            avatar = _clean_image(payload.avatar, MAX_AVATAR)
            conn.execute("UPDATE users SET avatar = %s WHERE id = %s", (avatar, user["id"]))
        conn.commit()
    return {"updated": True}


@router.post("/follow/{username}")
def follow(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        if target["id"] == user["id"]:
            raise HTTPException(status_code=400, detail="Khud ko follow nahi kar sakte")
        cur = conn.execute(
            "INSERT INTO follows (follower_id, following_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (user["id"], target["id"]),
        )
        if cur.rowcount:
            _notify(conn, target["id"], user["id"], "follow")
        conn.commit()
    return {"following": True}


@router.delete("/follow/{username}")
def unfollow(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        conn.execute("DELETE FROM follows WHERE follower_id = %s AND following_id = %s", (user["id"], target["id"]))
        conn.commit()
    return {"following": False}


@router.get("/followers/{username}")
def list_followers(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        rows = conn.execute(
            f"SELECT {USER_COLS} FROM follows f JOIN users u ON u.id = f.follower_id WHERE f.following_id = %s ORDER BY f.created_at DESC LIMIT 200",
            (target["id"],),
        ).fetchall()
    return {"users": [_verified(r) for r in rows]}


@router.get("/following/{username}")
def list_following(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        rows = conn.execute(
            f"SELECT {USER_COLS} FROM follows f JOIN users u ON u.id = f.following_id WHERE f.follower_id = %s ORDER BY f.created_at DESC LIMIT 200",
            (target["id"],),
        ).fetchall()
    return {"users": [_verified(r) for r in rows]}


@router.get("/search")
def search_users(q: str = "", user: dict = Depends(get_current_user)):
    q = (q or "").strip().lower()
    if not q:
        return []
    pattern = f"%{q}%"
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT u.username, COALESCE(u.display_name, u.username) AS display_name,
                   u.avatar, COALESCE(u.verified, FALSE) AS verified
            FROM users u
            WHERE LOWER(u.username) LIKE %s OR LOWER(COALESCE(u.display_name, '')) LIKE %s
            ORDER BY u.username LIMIT 20
            """,
            (pattern, pattern),
        ).fetchall()
    return [_verified(r) for r in rows]


@router.get("/posts")
def feed(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        posts = _fetch_posts(conn, user["id"])
    return {"posts": posts, "current_user": user["username"]}


@router.post("/posts", status_code=201)
def create_post(payload: PostCreate, user: dict = Depends(get_current_user)):
    content = payload.content.strip()
    image = _clean_image(payload.image, MAX_POST_IMAGE)
    if not content and not image:
        raise HTTPException(status_code=400, detail="Post khaali nahi ho sakti")
    with get_conn() as conn:
        row = conn.execute(
            "INSERT INTO posts (user_id, content, image) VALUES (%s, %s, %s) RETURNING id",
            (user["id"], content, image),
        ).fetchone()
        conn.commit()
        post = _fetch_posts(conn, user["id"], "WHERE p.id = %s", (row["id"],))
    return {"post": post[0]}


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        row = conn.execute("SELECT user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Post nahi mili")
        if row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Sirf apni post delete kar sakte hain")
        conn.execute("DELETE FROM posts WHERE id = %s", (post_id,))
        conn.commit()
    return {"deleted": True, "id": post_id}


@router.post("/posts/{post_id}/like")
def toggle_like(post_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        post = conn.execute("SELECT user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Post nahi mili")
        exists = conn.execute("SELECT 1 FROM post_likes WHERE post_id = %s AND user_id = %s", (post_id, user["id"])).fetchone()
        if exists:
            conn.execute("DELETE FROM post_likes WHERE post_id = %s AND user_id = %s", (post_id, user["id"]))
            liked = False
        else:
            conn.execute("INSERT INTO post_likes (post_id, user_id) VALUES (%s, %s)", (post_id, user["id"]))
            _notify(conn, post["user_id"], user["id"], "like", post_id)
            liked = True
        count = conn.execute("SELECT COUNT(*) AS c FROM post_likes WHERE post_id = %s", (post_id,)).fetchone()["c"]
        conn.commit()
    return {"liked": liked, "like_count": count}


@router.get("/posts/{post_id}/comments")
def list_comments(post_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT c.id AS comment_id, c.content,
                   TO_CHAR(c.created_at, 'DD Mon HH24:MI') AS created_at,
                   u.id AS author_id, u.username,
                   COALESCE(u.display_name, u.username) AS display_name, u.avatar,
                   COALESCE(u.verified, FALSE) AS verified
            FROM comments c JOIN users u ON u.id = c.user_id
            WHERE c.post_id = %s ORDER BY c.id ASC LIMIT 200
            """,
            (post_id,),
        ).fetchall()
    return {"comments": [
        {
            "id": r["comment_id"], "content": r["content"], "created_at": r["created_at"],
            "username": r["username"], "display_name": r["display_name"], "avatar": r["avatar"],
            "verified": bool(r["verified"]), "can_delete": r["author_id"] == user["id"],
        }
        for r in rows
    ]}


@router.post("/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: int, payload: TextPayload, user: dict = Depends(get_current_user)):
    content = (payload.content or payload.body or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="Comment khaali nahi ho sakta")
    with get_conn() as conn:
        post = conn.execute("SELECT user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Post nahi mili")
        row = conn.execute(
            "INSERT INTO comments (post_id, user_id, content) VALUES (%s, %s, %s) RETURNING id",
            (post_id, user["id"], content),
        ).fetchone()
        _notify(conn, post["user_id"], user["id"], "comment", post_id)
        conn.commit()
    return {"id": row["id"]}


@router.delete("/comments/{comment_id}")
def delete_comment(comment_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        row = conn.execute("SELECT user_id FROM comments WHERE id = %s", (comment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Comment nahi mila")
        if row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Sirf apna comment delete kar sakte hain")
        conn.execute("DELETE FROM comments WHERE id = %s", (comment_id,))
        conn.commit()
    return {"deleted": True}


@router.get("/notifications")
def get_notifications(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT n.id, n.kind, n.ref_id, n.is_read,
                   TO_CHAR(n.created_at, 'DD Mon HH24:MI') AS created_at,
                   u.username AS actor, COALESCE(u.display_name, u.username) AS actor_name,
                   u.avatar AS actor_avatar, COALESCE(u.verified, FALSE) AS actor_verified
            FROM notifications n JOIN users u ON u.id = n.actor_id
            WHERE n.user_id = %s ORDER BY n.id DESC LIMIT 50
            """,
            (user["id"],),
        ).fetchall()
        unread = conn.execute(
            "SELECT COUNT(*) AS c FROM notifications WHERE user_id = %s AND is_read = FALSE",
            (user["id"],),
        ).fetchone()["c"]
    return {"notifications": [dict(r) for r in rows], "unread": unread}


@router.post("/notifications/read")
def mark_read(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        conn.execute("UPDATE notifications SET is_read = TRUE WHERE user_id = %s AND is_read = FALSE", (user["id"],))
        conn.commit()
    return {"ok": True}


async def _ws_send_user(user_id: int, payload: dict):
    sockets = ws_clients.get(user_id)
    if not sockets:
        return
    for sock in list(sockets):
        try:
            await sock.send_json(payload)
        except Exception:
            sockets.discard(sock)


async def _broadcast_presence(user_id: int, username: str, online: bool):
    payload = {"type": "presence", "user": username, "online": online}
    for uid, sockets in list(ws_clients.items()):
        if uid == user_id:
            continue
        for sock in list(sockets):
            try:
                await sock.send_json(payload)
            except Exception:
                sockets.discard(sock)


def _save_dm(
    sender_id: int,
    sender_username: str,
    recipient_username: str,
    body: str,
    image: Optional[str] = None,
    reply_to_id: Optional[int] = None,
) -> dict:
    body = (body or "").strip()[:MAX_TEXT]
    image = _clean_image(image, MAX_DM_IMAGE)
    if not body and not image:
        return {"ok": False, "error": "Message ya photo khaali nahi ho sakti"}
    with get_conn() as conn:
        target = _get_user(conn, recipient_username)
        if not target:
            return {"ok": False, "error": "User nahi mila"}
        if target["id"] == sender_id:
            return {"ok": False, "error": "Khud ko message nahi bhej sakte"}
        reply_preview = None
        valid_reply_id = None
        if reply_to_id is not None:
            ref = conn.execute(
                """
                SELECT d.id, d.content, u.username AS sender
                FROM dms d JOIN users u ON u.id = d.sender_id
                WHERE d.id = %s
                """,
                (reply_to_id,),
            ).fetchone()
            if ref:
                valid_reply_id = ref["id"]
                reply_preview = {"id": ref["id"], "sender": ref["sender"], "body": ref["content"] or "[Photo]"}
        row = conn.execute(
            """
            INSERT INTO dms (sender_id, recipient_id, content, image, reply_to_id)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, TO_CHAR(created_at, 'DD Mon HH24:MI') AS created_at
            """,
            (sender_id, target["id"], body, image, valid_reply_id),
        ).fetchone()
        conn.commit()
    return {
        "ok": True,
        "id": row["id"],
        "sender_id": sender_id,
        "sender": sender_username,
        "recipient_id": target["id"],
        "recipient": target["username"],
        "body": body,
        "image": image,
        "reply_to_id": valid_reply_id,
        "reply_preview": reply_preview,
        "created_at": row["created_at"],
    }


async def _deliver_dm(result: dict):
    payload = {
        "type": "dm",
        "id": result["id"],
        "to": result["recipient"],
        "from": result["sender"],
        "body": result["body"],
        "image": result.get("image"),
        "reply_to_id": result.get("reply_to_id"),
        "reply_preview": result.get("reply_preview"),
        "created_at": result["created_at"],
    }
    for uid in (result["recipient_id"], result["sender_id"]):
        await _ws_send_user(uid, payload)


@router.get("/presence/online")
def online_users(user: dict = Depends(get_current_user)):
    ids = [uid for uid, sockets in ws_clients.items() if sockets]
    if not ids:
        return {"online": []}
    with get_conn() as conn:
        rows = conn.execute("SELECT username FROM users WHERE id = ANY(%s)", (ids,)).fetchall()
    return {"online": [r["username"] for r in rows]}


@router.get("/dm/threads")
def dm_threads(user: dict = Depends(get_current_user)):
    me_id = user["id"]
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.sender_id, d.recipient_id, d.content, d.image, d.read_at IS NULL AS unread,
                   TO_CHAR(d.created_at, 'DD Mon HH24:MI') AS created_at,
                   su.username AS s_username, COALESCE(su.display_name, su.username) AS s_name,
                   su.avatar AS s_avatar, COALESCE(su.verified, FALSE) AS s_verified,
                   ru.username AS r_username, COALESCE(ru.display_name, ru.username) AS r_name,
                   ru.avatar AS r_avatar, COALESCE(ru.verified, FALSE) AS r_verified
            FROM dms d
            JOIN users su ON su.id = d.sender_id
            JOIN users ru ON ru.id = d.recipient_id
            WHERE d.sender_id = %s OR d.recipient_id = %s
            ORDER BY d.id DESC LIMIT 500
            """,
            (me_id, me_id),
        ).fetchall()
    threads: dict = {}
    for r in rows:
        if r["sender_id"] == me_id:
            pid, pu, pn, pa, pv, is_inc_unread = (
                r["recipient_id"], r["r_username"], r["r_name"], r["r_avatar"], bool(r["r_verified"]), False
            )
        else:
            pid, pu, pn, pa, pv, is_inc_unread = (
                r["sender_id"], r["s_username"], r["s_name"], r["s_avatar"], bool(r["s_verified"]), bool(r["unread"])
            )
        last_txt = r["content"] or ("📷 Photo" if r.get("image") else "")
        t = threads.setdefault(pid, {
            "username": pu, "display_name": pn, "avatar": pa,
            "last": last_txt, "created_at": r["created_at"], "unread": 0,
            "verified": pv, "online": bool(ws_clients.get(pid)),
        })
        if is_inc_unread:
            t["unread"] += 1
    return {"threads": list(threads.values())}


@router.get("/messages/{username}")
def get_dm_messages(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        me_id, tid = user["id"], target["id"]
        rows = conn.execute(
            """
            SELECT d.id, d.sender_id, d.recipient_id, d.content AS body, d.image, d.reply_to_id,
                   COALESCE(rd.content, CASE WHEN rd.image IS NOT NULL THEN '[Photo]' END) AS reply_body,
                   ru.username AS reply_sender,
                   d.read_at, TO_CHAR(d.created_at, 'DD Mon HH24:MI') AS created_at,
                   su.username AS sender
            FROM dms d
            JOIN users su ON su.id = d.sender_id
            LEFT JOIN dms rd ON rd.id = d.reply_to_id
            LEFT JOIN users ru ON ru.id = rd.sender_id
            WHERE (d.sender_id = %s AND d.recipient_id = %s) OR (d.sender_id = %s AND d.recipient_id = %s)
            ORDER BY d.id ASC LIMIT 200
            """,
            (me_id, tid, tid, me_id),
        ).fetchall()
        conn.execute(
            "UPDATE dms SET read_at = CURRENT_TIMESTAMP WHERE sender_id = %s AND recipient_id = %s AND read_at IS NULL",
            (tid, me_id),
        )
        conn.commit()
    return {"messages": [dict(r) for r in rows]}


@router.get("/messages/{username}/paged")
def get_dm_messages_paged(
    username: str,
    before_id: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=40, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        me_id, tid = user["id"], target["id"]
        where_extra = "AND d.id < %s" if before_id else ""
        params = (me_id, tid, tid, me_id, before_id, limit) if before_id else (me_id, tid, tid, me_id, limit)
        rows = conn.execute(
            f"""
            SELECT d.id, d.sender_id, d.recipient_id, d.content AS body, d.image, d.reply_to_id,
                   COALESCE(rd.content, CASE WHEN rd.image IS NOT NULL THEN '[Photo]' END) AS reply_body,
                   ru.username AS reply_sender,
                   d.read_at, TO_CHAR(d.created_at, 'DD Mon HH24:MI') AS created_at,
                   su.username AS sender
            FROM dms d
            JOIN users su ON su.id = d.sender_id
            LEFT JOIN dms rd ON rd.id = d.reply_to_id
            LEFT JOIN users ru ON ru.id = rd.sender_id
            WHERE ((d.sender_id = %s AND d.recipient_id = %s) OR (d.sender_id = %s AND d.recipient_id = %s))
              {where_extra}
            ORDER BY d.id DESC LIMIT %s
            """,
            params,
        ).fetchall()
        conn.execute(
            "UPDATE dms SET read_at = CURRENT_TIMESTAMP WHERE sender_id = %s AND recipient_id = %s AND read_at IS NULL",
            (tid, me_id),
        )
        conn.commit()
    return {"messages": [dict(r) for r in reversed(rows)], "has_more": len(rows) == limit}


@router.post("/messages/{username}", status_code=201)
async def send_dm_message(username: str, payload: TextPayload, user: dict = Depends(get_current_user)):
    body = (payload.content or payload.body or "").strip()
    image = _clean_image(payload.image, MAX_DM_IMAGE)
    if not body and not image:
        raise HTTPException(status_code=400, detail="Message ya photo khaali nahi ho sakti")
    result = _save_dm(user["id"], user["username"], username, body, image, payload.reply_to_id)
    if not result.get("ok"):
        err = result.get("error") or "Message send nahi hua"
        code = 404 if "nahi mila" in err else 400
        raise HTTPException(status_code=code, detail=err)
    await _deliver_dm(result)
    return {
        "id": result["id"],
        "sender_id": result["sender_id"],
        "recipient_id": result["recipient_id"],
        "sender": result["sender"],
        "body": result["body"],
        "image": result.get("image"),
        "reply_to_id": result.get("reply_to_id"),
        "reply_preview": result.get("reply_preview"),
        "created_at": result["created_at"],
    }


@router.post("/dm/{username}", status_code=201)
async def send_dm_alias(username: str, payload: TextPayload, user: dict = Depends(get_current_user)):
    return await send_dm_message(username, payload, user)


@router.patch("/messages/{message_id}")
async def edit_dm_message(message_id: int, payload: DmEditPayload, user: dict = Depends(get_current_user)):
    new_body = payload.content.strip()
    if not new_body:
        raise HTTPException(status_code=400, detail="Message khaali nahi ho sakta")
    with get_conn() as conn:
        row = conn.execute("SELECT id, sender_id, recipient_id FROM dms WHERE id = %s", (message_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Message nahi mila")
        if row["sender_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Sirf apna message edit kar sakte hain")
        conn.execute("UPDATE dms SET content = %s WHERE id = %s", (new_body, message_id))
        conn.commit()
    event = {"type": "dm_edited", "id": message_id, "body": new_body, "by": user["username"]}
    await _ws_send_user(row["sender_id"], event)
    await _ws_send_user(row["recipient_id"], event)
    return {"id": message_id, "body": new_body, "edited": True}


@router.delete("/messages/{message_id}")
async def delete_dm_message(message_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        row = conn.execute("SELECT id, sender_id, recipient_id FROM dms WHERE id = %s", (message_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Message nahi mila")
        if row["sender_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Sirf apna message delete kar sakte hain")
        conn.execute("DELETE FROM dms WHERE id = %s", (message_id,))
        conn.commit()
    event = {"type": "dm_deleted", "id": message_id, "by": user["username"]}
    await _ws_send_user(row["sender_id"], event)
    await _ws_send_user(row["recipient_id"], event)
    return {"id": message_id, "deleted": True}


@router.post("/call/signal")
async def call_signal(payload: SignalPayload, user: dict = Depends(get_current_user)):
    kind = payload.kind.strip().lower()
    if kind not in ALLOWED_SIGNAL_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported signal type")
    with get_conn() as conn:
        target = _get_user(conn, payload.to)
    if not target:
        raise HTTPException(status_code=404, detail="User nahi mila")
    await _ws_send_user(
        target["id"],
        {"type": "call_signal", "from": user["username"], "kind": kind, "data": payload.data},
    )
    return {"sent": True}


@router.websocket("/ws/{token}")
async def websocket_endpoint(websocket: WebSocket, token: str):
    raw = (token or "").strip()
    user = _user_from_token(raw)
    if not user and len(raw) > 20:
        user = _user_from_token(raw[1:])
    if not user:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    uid = user["id"]
    ws_clients.setdefault(uid, set()).add(websocket)

    online_ids = [oid for oid, socks in ws_clients.items() if socks]
    with get_conn() as conn:
        online_rows = (
            conn.execute("SELECT username FROM users WHERE id = ANY(%s)", (online_ids,)).fetchall()
            if online_ids else []
        )
    await websocket.send_json({"type": "presence_snapshot", "online": [r["username"] for r in online_rows]})
    await _broadcast_presence(uid, user["username"], True)

    try:
        while True:
            raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except Exception:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON"})
                continue

            mtype = (msg.get("type") or "").strip().lower()
            if mtype == "ping":
                await websocket.send_json({"type": "pong"})
            elif mtype == "typing":
                target_name = (msg.get("to") or "").strip().lower()
                with get_conn() as conn:
                    target = _get_user(conn, target_name)
                if target:
                    await _ws_send_user(
                        target["id"],
                        {"type": "typing", "from": user["username"], "is_typing": bool(msg.get("is_typing", True))},
                    )
            elif mtype == "read":
                target_name = (msg.get("to") or "").strip().lower()
                with get_conn() as conn:
                    target = _get_user(conn, target_name)
                    if target:
                        conn.execute(
                            "UPDATE dms SET read_at = CURRENT_TIMESTAMP WHERE sender_id = %s AND recipient_id = %s AND read_at IS NULL",
                            (target["id"], uid),
                        )
                        conn.commit()
                        await _ws_send_user(target["id"], {"type": "read", "by": user["username"]})
            elif mtype == "signal":
                target_name = (msg.get("to") or "").strip().lower()
                kind = (msg.get("kind") or "").strip().lower()
                if kind in ALLOWED_SIGNAL_TYPES:
                    with get_conn() as conn:
                        target = _get_user(conn, target_name)
                    if target:
                        await _ws_send_user(
                            target["id"],
                            {"type": "signal", "from": user["username"], "kind": kind, "data": msg.get("data")},
                        )
            elif mtype == "dm":
                to_user = (msg.get("to") or "").strip()
                body = (msg.get("body") or msg.get("content") or "").strip()
                img = msg.get("image")
                reply_to_id = msg.get("reply_to_id")
                try:
                    saved = _save_dm(uid, user["username"], to_user, body, img, reply_to_id)
                except HTTPException as exc:
                    saved = {"ok": False, "error": exc.detail}
                if not saved.get("ok"):
                    await websocket.send_json({"type": "error", "detail": saved.get("error")})
                else:
                    await _deliver_dm(saved)
    except WebSocketDisconnect:
        pass
    finally:
        sockets = ws_clients.get(uid)
        if sockets:
            sockets.discard(websocket)
            if not sockets:
                ws_clients.pop(uid, None)
                await _broadcast_presence(uid, user["username"], False)
