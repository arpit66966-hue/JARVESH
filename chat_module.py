import asyncio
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
    from psycopg_pool import ConnectionPool
except ImportError:
    ConnectionPool = None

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
ALLOWED_REEL_USERS = {
    u.strip().lower()
    for u in (os.getenv("REEL_CREATORS") or "").split(",")
    if u.strip()
}

router = APIRouter(prefix="/api", tags=["jarvesh"])
ws_clients: dict[int, set[WebSocket]] = {}
_pool = None

USER_COLS = (
    "u.id, u.username, COALESCE(u.display_name, u.username) AS display_name, "
    "COALESCE(u.bio, '') AS bio, u.avatar, COALESCE(u.verified, FALSE) AS verified"
)


def init_pool():
    global _pool
    if not DATABASE_URL or ConnectionPool is None or _pool is not None:
        return
    _pool = ConnectionPool(
        conninfo=DATABASE_URL,
        min_size=1,
        max_size=10,
        max_lifetime=300,
        reconnect_timeout=10,
        open=True,
        check=ConnectionPool.check_connection,
        kwargs={"row_factory": dict_row, "autocommit": False, "connect_timeout": 10},
    )


def close_pool():
    global _pool
    if _pool is not None:
        try:
            _pool.close()
        except Exception:
            pass
        _pool = None


class _ConnCtx:
    def __init__(self):
        self._conn = None

    def __enter__(self):
        init_pool()
        if _pool is not None:
            try:
                self._conn = _pool.getconn(timeout=10)
                return self._conn
            except Exception:
                close_pool()
                init_pool()
                if _pool is not None:
                    self._conn = _pool.getconn(timeout=10)
                    return self._conn
        self._conn = psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=10)
        return self._conn

    def __exit__(self, exc_type, exc, tb):
        if self._conn is None:
            return False
        broken = isinstance(exc, (psycopg.OperationalError, psycopg.InterfaceError))
        if _pool is not None:
            try:
                if broken:
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                elif exc_type is not None:
                    self._conn.rollback()
                elif self._conn.info.transaction_status == psycopg.pq.TransactionStatus.INTRANS:
                    self._conn.commit()
            except Exception:
                broken = True
            try:
                _pool.putconn(self._conn)
            except Exception:
                pass
        else:
            try:
                if exc_type is not None and not broken:
                    self._conn.rollback()
                self._conn.close()
            except Exception:
                pass
        return False


def get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set")
    return _ConnCtx()


def _run_db(fn):
    try:
        with get_conn() as conn:
            return fn(conn)
    except (psycopg.OperationalError, psycopg.InterfaceError):
        close_pool()
        with get_conn() as conn:
            return fn(conn)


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
    init_pool()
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
                read_at TIMESTAMP NULL,
                deleted_by_sender BOOLEAN NOT NULL DEFAULT FALSE,
                deleted_by_recipient BOOLEAN NOT NULL DEFAULT FALSE,
                deleted_for_everyone BOOLEAN NOT NULL DEFAULT FALSE
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reels (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                caption TEXT NOT NULL DEFAULT '',
                video_url TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reel_likes (
                reel_id INTEGER NOT NULL REFERENCES reels(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                PRIMARY KEY (reel_id, user_id)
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
            "ALTER TABLE dms ADD COLUMN IF NOT EXISTS deleted_by_sender BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE dms ADD COLUMN IF NOT EXISTS deleted_by_recipient BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE dms ADD COLUMN IF NOT EXISTS deleted_for_everyone BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE dms ALTER COLUMN content SET DEFAULT ''",
        ]:
            conn.execute(stmt)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_id_desc ON posts(id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_user_id ON posts(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dms_sender ON dms(sender_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dms_recipient ON dms(recipient_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dms_pair_id ON dms(sender_id, recipient_id, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reels_id_desc ON reels(id DESC)")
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


class DMSendPayload(TextPayload):
    recipient: str = Field(..., min_length=1, max_length=40)
    client_temp_id: Optional[str] = Field(None, max_length=80)


class ReelCreate(BaseModel):
    caption: str = Field("", max_length=500)
    video_url: str = Field(..., min_length=5, max_length=2000)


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
    def _q(conn):
        return conn.execute(
            """
            SELECT u.id, u.username, COALESCE(u.display_name, u.username) AS display_name,
                   COALESCE(u.verified, FALSE) AS verified
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token = %s LIMIT 1
            """,
            (token,),
        ).fetchone()
    row = _run_db(_q)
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
    try:
        def _tx(conn):
            cols = _get_user_columns(conn)
            if conn.execute("SELECT id FROM users WHERE LOWER(TRIM(username)) = %s LIMIT 1", (username,)).fetchone():
                raise HTTPException(status_code=409, detail="Username already exists")
            insert_cols = ["username", "password_hash", "verified"]
            insert_vals = [username, pw_hash, False]
            if "display_name" in cols:
                insert_cols.insert(1, "display_name")
                insert_vals.insert(1, username)
            if "password" in cols:
                insert_cols.append("password")
                insert_vals.append(pw_hash)
            user = conn.execute(
                f"INSERT INTO users ({', '.join(insert_cols)}) "
                f"VALUES ({', '.join(['%s'] * len(insert_cols))}) RETURNING id, username, COALESCE(verified, FALSE) AS verified",
                tuple(insert_vals),
            ).fetchone()
            conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
            conn.commit()
            return user

        user = _run_db(_tx)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Signup DB error: {e}")
    _set_auth_cookie(response, token)
    return {"token": token, "user": {"id": user["id"], "username": user["username"], "verified": bool(user["verified"])}}


@router.post("/login")
def login(payload: AuthPayload, response: Response):
    username = payload.username.strip().lower()
    token = secrets.token_urlsafe(32)
    try:
        def _tx(conn):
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
            if not stored or not _verify_stored_password(payload.password, stored):
                raise HTTPException(status_code=401, detail="Credentials galat hain")
            conn.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user["id"]))
            conn.commit()
            return user

        user = _run_db(_tx)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Login DB error: {e}")
    _set_auth_cookie(response, token)
    return {"token": token, "user": {"id": user["id"], "username": user["username"], "verified": bool(user.get("verified"))}}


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
        if not target or target["id"] == user["id"]:
            raise HTTPException(status_code=400, detail="Invalid follow request")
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
        if not row or row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Permission nahi hai")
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
            SELECT c.id AS comment_id, c.content, TO_CHAR(c.created_at, 'DD Mon HH24:MI') AS created_at,
                   u.id AS author_id, u.username, COALESCE(u.display_name, u.username) AS display_name,
                   u.avatar, COALESCE(u.verified, FALSE) AS verified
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
        if not row or row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Permission nahi hai")
        conn.execute("DELETE FROM comments WHERE id = %s", (comment_id,))
        conn.commit()
    return {"deleted": True}


@router.get("/notifications")
def get_notifications(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT n.id, n.kind, n.ref_id, n.is_read, TO_CHAR(n.created_at, 'DD Mon HH24:MI') AS created_at,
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


async def _ws_send_users(user_ids: list[int], payload: dict):
    tasks = [_ws_send_user(uid, payload) for uid in set(user_ids)]
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


async def _broadcast_presence(user_id: int, username: str, online: bool):
    payload = {"type": "presence", "user": username, "online": online}
    tasks = []
    for uid, sockets in list(ws_clients.items()):
        if uid == user_id:
            continue
        for sock in list(sockets):
            tasks.append(_safe_send(uid, sock, payload))
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


async def _safe_send(uid: int, sock: WebSocket, payload: dict):
    try:
        await sock.send_json(payload)
    except Exception:
        socks = ws_clients.get(uid)
        if socks:
            socks.discard(sock)


@router.get("/presence/online")
def presence_online(user: dict = Depends(get_current_user)):
    online_ids = [uid for uid, socks in ws_clients.items() if socks]
    if not online_ids:
        return {"users": [], "online": []}
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, username, COALESCE(display_name, username) AS display_name FROM users WHERE id = ANY(%s)",
            (online_ids,),
        ).fetchall()
    return {"users": [dict(r) for r in rows], "online": [r["username"] for r in rows]}


def _save_dm_sync(
    sender_id: int,
    sender_username: str,
    recipient_username: str,
    body: str,
    image: Optional[str] = None,
    reply_to_id: Optional[int] = None,
    client_temp_id: Optional[str] = None,
) -> dict:
    body = (body or "").strip()[:MAX_TEXT]
    image = _clean_image(image, MAX_DM_IMAGE)
    if not body and not image:
        return {"ok": False, "error": "Message ya photo khaali nahi ho sakti"}
    with get_conn() as conn:
        row = conn.execute(
            """
            WITH target AS (
                SELECT id, username
                FROM users
                WHERE LOWER(TRIM(username)) = %s
                  AND id <> %s
                LIMIT 1
            ),
            ref_msg AS (
                SELECT id, content, deleted_for_everyone
                FROM dms
                WHERE id = %s
                LIMIT 1
            ),
            inserted AS (
                INSERT INTO dms (sender_id, recipient_id, content, image, reply_to_id)
                SELECT %s, target.id, %s, %s, ref_msg.id
                FROM target
                LEFT JOIN ref_msg ON TRUE
                RETURNING id, recipient_id, reply_to_id, TO_CHAR(created_at, 'HH24:MI') AS created_at
            )
            SELECT
                inserted.id,
                inserted.recipient_id,
                target.username AS recipient_username,
                inserted.reply_to_id,
                inserted.created_at,
                ref_msg.content AS ref_content,
                ref_msg.deleted_for_everyone AS ref_deleted
            FROM inserted
            JOIN target ON target.id = inserted.recipient_id
            LEFT JOIN ref_msg ON ref_msg.id = inserted.reply_to_id
            """,
            (
                (recipient_username or "").strip().lower(),
                sender_id,
                reply_to_id,
                sender_id,
                body,
                image,
            ),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "Invalid recipient"}
        conn.commit()

    reply_preview = None
    if row["reply_to_id"] is not None:
        if row["ref_deleted"]:
            reply_preview = "Message unsend kar diya gaya"
        else:
            reply_preview = (row["ref_content"] or "[Photo]")[:80]

    msg = {
        "id": row["id"],
        "client_temp_id": client_temp_id,
        "sender": sender_username,
        "recipient": row["recipient_username"],
        "body": body,
        "content": body,
        "image": image,
        "reply_to_id": row["reply_to_id"],
        "reply_preview": reply_preview,
        "created_at": row["created_at"],
        "deleted_for_everyone": False,
    }
    return {"ok": True, "message": msg, "recipient_id": row["recipient_id"]}


async def _save_dm(
    sender_id: int,
    sender_username: str,
    recipient_username: str,
    body: str,
    image: Optional[str] = None,
    reply_to_id: Optional[int] = None,
    client_temp_id: Optional[str] = None,
) -> dict:
    return await asyncio.to_thread(
        _save_dm_sync,
        sender_id,
        sender_username,
        recipient_username,
        body,
        image,
        reply_to_id,
        client_temp_id,
    )


@router.post("/dm/send")
async def dm_send(payload: DMSendPayload, user: dict = Depends(get_current_user)):
    body = (payload.content or payload.body or "").strip()
    res = await _save_dm(
        sender_id=user["id"],
        sender_username=user["username"],
        recipient_username=payload.recipient,
        body=body,
        image=payload.image,
        reply_to_id=payload.reply_to_id,
        client_temp_id=payload.client_temp_id,
    )
    if not res["ok"]:
        raise HTTPException(status_code=400, detail=res["error"])
    asyncio.create_task(_ws_send_users([user["id"], res["recipient_id"]], {"type": "dm", "message": res["message"]}))
    return {"ok": True, "message": res["message"]}


@router.get("/dm/threads")
def dm_threads(user: dict = Depends(get_current_user)):
    uid = user["id"]
    online_ids = {k for k, v in ws_clients.items() if v}
    with get_conn() as conn:
        rows = conn.execute(
            """
            WITH partners AS (
                SELECT DISTINCT CASE WHEN sender_id = %s THEN recipient_id ELSE sender_id END AS partner_id
                FROM dms
                WHERE (sender_id = %s AND NOT deleted_by_sender)
                   OR (recipient_id = %s AND NOT deleted_by_recipient)
            )
            SELECT u.id, u.username, COALESCE(u.display_name, u.username) AS display_name,
                   u.avatar, COALESCE(u.verified, FALSE) AS verified,
                   last_dm.content AS last_message,
                   TO_CHAR(last_dm.created_at, 'HH24:MI') AS last_time,
                   COALESCE(unread_dm.cnt, 0) AS unread
            FROM partners p
            JOIN users u ON u.id = p.partner_id
            LEFT JOIN LATERAL (
                SELECT content, created_at
                FROM dms d
                WHERE ((d.sender_id = %s AND d.recipient_id = u.id AND NOT d.deleted_by_sender)
                    OR (d.sender_id = u.id AND d.recipient_id = %s AND NOT d.deleted_by_recipient))
                ORDER BY d.id DESC
                LIMIT 1
            ) last_dm ON TRUE
            LEFT JOIN LATERAL (
                SELECT COUNT(*) AS cnt
                FROM dms d
                WHERE d.sender_id = u.id AND d.recipient_id = %s
                  AND d.read_at IS NULL AND NOT d.deleted_by_recipient AND NOT d.deleted_for_everyone
            ) unread_dm ON TRUE
            ORDER BY last_dm.created_at DESC NULLS LAST, u.username
            """,
            (uid, uid, uid, uid, uid, uid),
        ).fetchall()
    threads = []
    for r in rows:
        d = _verified(r)
        d["online"] = d["id"] in online_ids
        threads.append(d)
    return {"threads": threads}


@router.get("/dm/{username}")
def get_dm_history(username: str, after_id: int = Query(0, ge=0), user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        tid = target["id"]
        rows = conn.execute(
            """
            SELECT d.id, d.sender_id, d.recipient_id, d.content, d.image, d.reply_to_id,
                   d.deleted_for_everyone, d.read_at,
                   TO_CHAR(d.created_at, 'HH24:MI') AS created_at,
                   su.username AS sender, ru.username AS recipient,
                   ref.content AS ref_content, ref.image AS ref_image,
                   ref.deleted_for_everyone AS ref_deleted
            FROM dms d
            JOIN users su ON su.id = d.sender_id
            JOIN users ru ON ru.id = d.recipient_id
            LEFT JOIN dms ref ON ref.id = d.reply_to_id
            WHERE ((d.sender_id = %s AND d.recipient_id = %s AND NOT d.deleted_by_sender)
                OR (d.sender_id = %s AND d.recipient_id = %s AND NOT d.deleted_by_recipient))
              AND d.id > %s
            ORDER BY d.id ASC
            LIMIT 200
            """,
            (uid, tid, tid, uid, after_id),
        ).fetchall()
        conn.execute(
            "UPDATE dms SET read_at = CURRENT_TIMESTAMP WHERE sender_id = %s AND recipient_id = %s AND read_at IS NULL",
            (tid, uid),
        )
        conn.commit()
    msgs = []
    for r in rows:
        reply_preview = None
        if r["reply_to_id"] is not None:
            reply_preview = "Message unsend kar diya gaya" if r["ref_deleted"] else (r["ref_content"] or "[Photo]")[:80]
        msgs.append({
            "id": r["id"],
            "sender": r["sender"],
            "recipient": r["recipient"],
            "body": "" if r["deleted_for_everyone"] else (r["content"] or ""),
            "content": "" if r["deleted_for_everyone"] else (r["content"] or ""),
            "image": None if r["deleted_for_everyone"] else r["image"],
            "reply_to_id": r["reply_to_id"],
            "reply_preview": reply_preview,
            "created_at": r["created_at"],
            "read": r["read_at"] is not None,
            "deleted_for_everyone": bool(r["deleted_for_everyone"]),
        })
    return {"messages": msgs}


@router.post("/dm/{username}")
async def post_dm_history(username: str, payload: TextPayload, user: dict = Depends(get_current_user)):
    body = (payload.content or payload.body or "").strip()
    res = await _save_dm(user["id"], user["username"], username, body, payload.image, payload.reply_to_id)
    if not res["ok"]:
        raise HTTPException(status_code=400, detail=res["error"])
    asyncio.create_task(_ws_send_users([user["id"], res["recipient_id"]], {"type": "dm", "message": res["message"]}))
    return {"ok": True, "message": res["message"]}


@router.delete("/dm/message/{msg_id}")
async def delete_dm(msg_id: int, scope: str = Query("me"), user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM dms WHERE id = %s", (msg_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Message nahi mila")
        if row["sender_id"] != uid and row["recipient_id"] != uid:
            raise HTTPException(status_code=403, detail="Permission nahi hai")
        if scope == "everyone":
            if row["sender_id"] != uid:
                raise HTTPException(status_code=403, detail="Sirf sender unsend kar sakta hai")
            conn.execute("UPDATE dms SET deleted_for_everyone = TRUE, content = '', image = NULL WHERE id = %s", (msg_id,))
        else:
            if row["sender_id"] == uid:
                conn.execute("UPDATE dms SET deleted_by_sender = TRUE WHERE id = %s", (msg_id,))
            else:
                conn.execute("UPDATE dms SET deleted_by_recipient = TRUE WHERE id = %s", (msg_id,))
        conn.commit()
    payload = {"type": "dm_deleted", "id": msg_id, "scope": scope, "by": user["username"]}
    asyncio.create_task(_ws_send_users([row["sender_id"], row["recipient_id"]], payload))
    return {"deleted": True, "id": msg_id, "scope": scope}


@router.delete("/dm/thread/{username}")
def delete_dm_thread(username: str, user: dict = Depends(get_current_user)):
    uid = user["id"]
    with get_conn() as conn:
        target = _get_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        tid = target["id"]
        conn.execute("UPDATE dms SET deleted_by_sender = TRUE WHERE sender_id = %s AND recipient_id = %s", (uid, tid))
        conn.execute("UPDATE dms SET deleted_by_recipient = TRUE WHERE sender_id = %s AND recipient_id = %s", (tid, uid))
        conn.commit()
    return {"deleted": True}


@router.get("/reels")
def list_reels(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT r.id, r.user_id, r.caption, r.video_url,
                   TO_CHAR(r.created_at, 'DD Mon HH24:MI') AS created_at,
                   u.username, COALESCE(u.display_name, u.username) AS display_name,
                   u.avatar, COALESCE(u.verified, FALSE) AS verified,
                   (SELECT COUNT(*) FROM reel_likes rl WHERE rl.reel_id = r.id) AS like_count,
                   EXISTS (SELECT 1 FROM reel_likes rl WHERE rl.reel_id = r.id AND rl.user_id = %s) AS liked_by_me
            FROM reels r JOIN users u ON u.id = r.user_id
            ORDER BY r.id DESC LIMIT 50
            """,
            (user["id"],),
        ).fetchall()
    can_post = (not ALLOWED_REEL_USERS) or (user["username"].lower() in ALLOWED_REEL_USERS)
    out = []
    for r in rows:
        d = _verified(r)
        d["can_delete"] = d["user_id"] == user["id"]
        out.append(d)
    return {"reels": out, "can_post": can_post}


@router.post("/reels", status_code=201)
def create_reel(payload: ReelCreate, user: dict = Depends(get_current_user)):
    if ALLOWED_REEL_USERS and user["username"].lower() not in ALLOWED_REEL_USERS:
        raise HTTPException(status_code=403, detail="Reel upload permission nahi hai")
    url = payload.video_url.strip()
    if not (url.startswith("https://") or url.startswith("http://") or url.startswith("/")):
        raise HTTPException(status_code=400, detail="Valid video URL daalo")
    with get_conn() as conn:
        row = conn.execute(
            "INSERT INTO reels (user_id, caption, video_url) VALUES (%s, %s, %s) RETURNING id",
            (user["id"], payload.caption.strip(), url),
        ).fetchone()
        conn.commit()
    return {"id": row["id"]}


@router.post("/reels/{reel_id}/like")
def toggle_reel_like(reel_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM reel_likes WHERE reel_id = %s AND user_id = %s", (reel_id, user["id"])).fetchone()
        if exists:
            conn.execute("DELETE FROM reel_likes WHERE reel_id = %s AND user_id = %s", (reel_id, user["id"]))
            liked = False
        else:
            conn.execute("INSERT INTO reel_likes (reel_id, user_id) VALUES (%s, %s)", (reel_id, user["id"]))
            liked = True
        cnt = conn.execute("SELECT COUNT(*) AS c FROM reel_likes WHERE reel_id = %s", (reel_id,)).fetchone()["c"]
        conn.commit()
    return {"liked": liked, "like_count": cnt}


@router.delete("/reels/{reel_id}")
def delete_reel(reel_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        row = conn.execute("SELECT user_id FROM reels WHERE id = %s", (reel_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Permission nahi hai")
        conn.execute("DELETE FROM reels WHERE id = %s", (reel_id,))
        conn.commit()
    return {"deleted": True}


@router.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    token = (websocket.query_params.get("token") or websocket.cookies.get(COOKIE_NAME) or "").strip()
    user = await asyncio.to_thread(_user_from_token, token)
    if not user:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    uid = user["id"]
    ws_clients.setdefault(uid, set()).add(websocket)
    await websocket.accept()
    asyncio.create_task(_broadcast_presence(uid, user["username"], True))

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            kind = data.get("type")

            if kind == "dm":
                res = await _save_dm(
                    sender_id=uid,
                    sender_username=user["username"],
                    recipient_username=data.get("recipient") or data.get("to") or "",
                    body=data.get("content") or data.get("body") or "",
                    image=data.get("image"),
                    reply_to_id=data.get("reply_to_id"),
                    client_temp_id=data.get("client_temp_id"),
                )
                if not res["ok"]:
                    await websocket.send_json({
                        "type": "error",
                        "error": res["error"],
                        "client_temp_id": data.get("client_temp_id"),
                    })
                    continue
                asyncio.create_task(_ws_send_users([uid, res["recipient_id"]], {"type": "dm", "message": res["message"]}))

            elif kind == "typing":
                target_u = (data.get("to") or data.get("recipient") or "").strip().lower()
                if target_u:
                    target = await asyncio.to_thread(_get_user_by_name_only, target_u)
                    if target:
                        asyncio.create_task(_ws_send_user(target["id"], {"type": "typing", "from": user["username"]}))

            elif kind == "signal":
                sig_type = data.get("signal_type") or (data.get("data") or {}).get("type")
                if sig_type not in ALLOWED_SIGNAL_TYPES:
                    continue
                target_u = (data.get("to") or data.get("recipient") or "").strip().lower()
                target = await asyncio.to_thread(_get_user_by_name_only, target_u)
                if target:
                    payload = {
                        "type": "signal",
                        "from": user["username"],
                        "kind": data.get("kind") or "voice",
                        "signal_type": sig_type,
                        "data": data.get("data") if data.get("data") is not None else data,
                    }
                    asyncio.create_task(_ws_send_user(target["id"], payload))
    except WebSocketDisconnect:
        pass
    finally:
        socks = ws_clients.get(uid)
        if socks:
            socks.discard(websocket)
            if not socks:
                ws_clients.pop(uid, None)
                asyncio.create_task(_broadcast_presence(uid, user["username"], False))


def _get_user_by_name_only(username: str) -> Optional[dict]:
    if not username:
        return None
    with get_conn() as conn:
        return _get_user(conn, username)
