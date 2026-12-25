import asyncio
import hashlib
import hmac
import os
import secrets
from typing import Optional

from fastapi import (
    APIRouter, Depends, HTTPException, Request, Response,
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
ADMIN_USERNAME = (os.getenv("ADMIN_USERNAME") or "hacker_boyz_99").strip().lower()
COOKIE_NAME = "jarvesh_token"
MAX_MESSAGE_LENGTH = 1000
ALLOWED_SIGNAL_TYPES = {"ring", "offer", "answer", "candidate", "decline", "end"}

router = APIRouter(prefix="/api", tags=["jarvesh"])

# Live DM sockets: user_id -> set of WebSocket connections (single worker only).
ws_clients: dict[int, set] = {}


def get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


# ---------------- PASSWORD ----------------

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


# ---------------- DATABASE SETUP ----------------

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
        conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS bio TEXT;")

        # Purane schema ke extra NOT NULL columns (pw_salt, display_name, password) ko nullable karein.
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS follows (
                follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                following_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (follower_id, following_id),
                CHECK (follower_id <> following_id)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS post_likes (
                post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (post_id, user_id)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                actor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                kind TEXT NOT NULL,
                ref_id INTEGER,
                is_read BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dms (
                id SERIAL PRIMARY KEY,
                sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                read_at TIMESTAMP NULL
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_id_desc ON posts(id DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_id_desc ON messages(id DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dms_sender ON dms(sender_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dms_recipient ON dms(recipient_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, id);")
        conn.commit()


def init_auth_posts_tables():
    init_db()


# ---------------- MODELS ----------------

class AuthPayload(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class PostCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


class ProfileUpdate(BaseModel):
    display_name: Optional[str] = Field(None, max_length=40)
    bio: Optional[str] = Field(None, max_length=160)


class VerifyPayload(BaseModel):
    verified: bool


# ---------------- HELPERS ----------------

def _is_admin_username(username: Optional[str]) -> bool:
    return bool(ADMIN_USERNAME and (username or "").strip().lower() == ADMIN_USERNAME)


def _with_verified(row: dict) -> dict:
    row = dict(row)
    row["verified"] = bool(row.get("verified")) or _is_admin_username(row.get("username"))
    return row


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


def _user_from_token(token: str) -> Optional[dict]:
    if not token:
        return None
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, COALESCE(u.verified, FALSE) AS verified
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = %s
            LIMIT 1
            """,
            (token,),
        ).fetchone()
    return dict(row) if row else None


def get_current_user(request: Request) -> dict:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")
    user = _user_from_token(token)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    return user


def _lookup_user(conn, username: str) -> Optional[dict]:
    row = conn.execute(
        """
        SELECT id, username,
               COALESCE(display_name, username) AS display_name,
               COALESCE(bio, '') AS bio,
               COALESCE(verified, FALSE) AS verified
        FROM users
        WHERE LOWER(TRIM(username)) = %s
        LIMIT 1
        """,
        ((username or "").strip().lower(),),
    ).fetchone()
    return dict(row) if row else None


def _find_user(username: str) -> Optional[dict]:
    with get_conn() as conn:
        return _lookup_user(conn, username)


def _notify(conn, user_id: int, actor_id: int, kind: str, ref_id: Optional[int] = None):
    if user_id == actor_id:
        return
    conn.execute(
        "INSERT INTO notifications (user_id, actor_id, kind, ref_id) VALUES (%s, %s, %s, %s)",
        (user_id, actor_id, kind, ref_id),
    )


# ---------------- AUTH ----------------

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
        "user": {"id": user["id"], "username": user["username"], "verified": bool(user["verified"]) or is_admin},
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


# ---------------- PROFILE, FOLLOW, SEARCH ----------------

@router.get("/profile/{username}")
def get_profile(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _lookup_user(conn, username)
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

    return {
        **_with_verified(target),
        **dict(counts),
        "is_me": tid == user["id"],
    }


@router.put("/profile")
def update_profile(payload: ProfileUpdate, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        if payload.display_name is not None:
            name = payload.display_name.strip() or user["username"]
            conn.execute("UPDATE users SET display_name = %s WHERE id = %s", (name, user["id"]))
        if payload.bio is not None:
            conn.execute("UPDATE users SET bio = %s WHERE id = %s", (payload.bio.strip(), user["id"]))
        conn.commit()
    return {"updated": True}


@router.post("/follow/{username}")
def follow(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _lookup_user(conn, username)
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
        target = _lookup_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        conn.execute(
            "DELETE FROM follows WHERE follower_id = %s AND following_id = %s",
            (user["id"], target["id"]),
        )
        conn.commit()
    return {"following": False}


@router.get("/followers/{username}")
def get_followers(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _lookup_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        rows = conn.execute(
            """
            SELECT u.username, COALESCE(u.display_name, u.username) AS display_name,
                   COALESCE(u.verified, FALSE) AS verified
            FROM follows f
            JOIN users u ON u.id = f.follower_id
            WHERE f.following_id = %s
            ORDER BY f.created_at DESC
            LIMIT 200
            """,
            (target["id"],),
        ).fetchall()
    return {"users": [_with_verified(r) for r in rows]}


@router.get("/following/{username}")
def get_following(username: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        target = _lookup_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        rows = conn.execute(
            """
            SELECT u.username, COALESCE(u.display_name, u.username) AS display_name,
                   COALESCE(u.verified, FALSE) AS verified
            FROM follows f
            JOIN users u ON u.id = f.following_id
            WHERE f.follower_id = %s
            ORDER BY f.created_at DESC
            LIMIT 200
            """,
            (target["id"],),
        ).fetchall()
    return {"users": [_with_verified(r) for r in rows]}


# Index.html ka DM search list (plain array) expect karta hai.
@router.get("/search")
def search_users(q: str = "", user: dict = Depends(get_current_user)):
    q = (q or "").strip().lower()
    if not q:
        return []
    pattern = f"%{q}%"
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT username, COALESCE(display_name, username) AS display_name,
                   COALESCE(verified, FALSE) AS verified
            FROM users
            WHERE LOWER(username) LIKE %s OR LOWER(COALESCE(display_name, '')) LIKE %s
            ORDER BY username
            LIMIT 20
            """,
            (pattern, pattern),
        ).fetchall()
    return [_with_verified(r) for r in rows]


# ---------------- POSTS ----------------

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
                COALESCE(u.verified, FALSE) AS verified,
                (SELECT COUNT(*) FROM post_likes pl WHERE pl.post_id = p.id) AS like_count,
                EXISTS (SELECT 1 FROM post_likes pl WHERE pl.post_id = p.id AND pl.user_id = %s) AS liked_by_me
            FROM posts p
            JOIN users u ON u.id = p.user_id
            ORDER BY p.id DESC
            LIMIT 100
            """,
            (uid,),
        ).fetchall()

    posts = []
    for r in rows:
        row = _with_verified(r)
        row["can_delete"] = bool(admin or row["user_id"] == uid)
        posts.append(row)
    return {"posts": posts, "current_user": user["username"], "is_admin": admin}


@router.post("/posts", status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, user: dict = Depends(get_current_user)):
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
            "verified": bool(user["verified"]) or _is_admin_username(user["username"]),
            "like_count": 0,
            "liked_by_me": False,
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


@router.post("/posts/{post_id}/like")
def toggle_like(post_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        post = conn.execute("SELECT id, user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")

        existing = conn.execute(
            "SELECT 1 FROM post_likes WHERE post_id = %s AND user_id = %s",
            (post_id, user["id"]),
        ).fetchone()

        if existing:
            conn.execute(
                "DELETE FROM post_likes WHERE post_id = %s AND user_id = %s",
                (post_id, user["id"]),
            )
            liked = False
        else:
            conn.execute(
                "INSERT INTO post_likes (post_id, user_id) VALUES (%s, %s)",
                (post_id, user["id"]),
            )
            _notify(conn, post["user_id"], user["id"], "like", post_id)
            liked = True

        count = conn.execute(
            "SELECT COUNT(*) AS c FROM post_likes WHERE post_id = %s",
            (post_id,),
        ).fetchone()["c"]
        conn.commit()
    return {"liked": liked, "like_count": count}


# ---------------- NOTIFICATIONS ----------------

@router.get("/notifications")
def get_notifications(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT n.id, n.kind, n.ref_id, n.is_read,
                   u.username AS actor,
                   TO_CHAR(n.created_at, 'DD Mon HH24:MI') AS created_at
            FROM notifications n
            JOIN users u ON u.id = n.actor_id
            WHERE n.user_id = %s
            ORDER BY n.id DESC
            LIMIT 50
            """,
            (user["id"],),
        ).fetchall()
        unread = conn.execute(
            "SELECT COUNT(*) AS c FROM notifications WHERE user_id = %s AND is_read = FALSE",
            (user["id"],),
        ).fetchone()["c"]
    return {"notifications": [dict(r) for r in rows], "unread": unread}


@router.post("/notifications/read")
def mark_notifications_read(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = TRUE WHERE user_id = %s AND is_read = FALSE",
            (user["id"],),
        )
        conn.commit()
    return {"ok": True}


# ---------------- GLOBAL CHAT (purana) ----------------

@router.get("/messages/global")
def get_global_messages(user: dict = Depends(get_current_user)):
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
    return {"messages": [_with_verified(r) for r in reversed(rows)]}


@router.post("/messages/global", status_code=status.HTTP_201_CREATED)
def send_global_message(payload: MessageCreate, user: dict = Depends(get_current_user)):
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


# ---------------- DIRECT MESSAGES ----------------

def _save_dm(sender_id: int, sender_username: str, recipient_username: str, body: str) -> dict:
    body = (body or "").strip()[:MAX_MESSAGE_LENGTH]
    if not body:
        return {"ok": False, "error": "Message khaali nahi ho sakta"}

    with get_conn() as conn:
        target = _lookup_user(conn, recipient_username)
        if not target:
            return {"ok": False, "error": "User nahi mila"}
        if target["id"] == sender_id:
            return {"ok": False, "error": "Khud ko message nahi bhej sakte"}

        row = conn.execute(
            """
            INSERT INTO dms (sender_id, recipient_id, content)
            VALUES (%s, %s, %s)
            RETURNING TO_CHAR(created_at, 'DD Mon HH24:MI') AS created_at
            """,
            (sender_id, target["id"], body),
        ).fetchone()
        conn.commit()

    return {
        "ok": True,
        "sender_id": sender_id,
        "sender": sender_username,
        "recipient_id": target["id"],
        "recipient": target["username"],
        "body": body,
        "created_at": row["created_at"],
    }


async def _deliver_dm(result: dict):
    """Live DM ko receiver aur sender dono ke open sockets par bhejo."""
    payload = {
        "type": "dm",
        "to": result["recipient"],
        "from": result["sender"],
        "body": result["body"],
        "created_at": result["created_at"],
    }
    for uid in (result["recipient_id"], result["sender_id"]):
        for sock in list(ws_clients.get(uid, set())):
            try:
                await sock.send_json(payload)
            except Exception:
                ws_clients.get(uid, set()).discard(sock)


@router.get("/dm/threads")
def dm_threads(user: dict = Depends(get_current_user)):
    me_id = user["id"]
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.sender_id, d.recipient_id, d.content,
                   d.read_at IS NULL AS unread,
                   su.username AS sender,
                   ru.username AS recipient,
                   TO_CHAR(d.created_at, 'DD Mon HH24:MI') AS created_at
            FROM dms d
            JOIN users su ON su.id = d.sender_id
            JOIN users ru ON ru.id = d.recipient_id
            WHERE d.sender_id = %s OR d.recipient_id = %s
            ORDER BY d.id DESC
            LIMIT 500
            """,
            (me_id, me_id),
        ).fetchall()

    threads: dict[int, dict] = {}
    for r in rows:
        r = dict(r)
        partner_is_sender = r["sender_id"] != me_id
        pid = r["sender_id"] if partner_is_sender else r["recipient_id"]
        partner = r["sender"] if partner_is_sender else r["recipient"]

        thread = threads.setdefault(
            pid,
            {"username": partner, "last": r["content"], "time": r["created_at"], "unread": 0},
        )
        if r["recipient_id"] == me_id and r["unread"]:
            thread["unread"] += 1

    return {"threads": list(threads.values())}


@router.get("/dm/{username}")
@router.get("/messages/{username}")
def dm_history(username: str, user: dict = Depends(get_current_user)):
    me_id = user["id"]
    with get_conn() as conn:
        target = _lookup_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        tid = target["id"]

        rows = conn.execute(
            """
            SELECT su.username AS sender,
                   d.content AS body,
                   TO_CHAR(d.created_at, 'DD Mon HH24:MI') AS created_at
            FROM dms d
            JOIN users su ON su.id = d.sender_id
            WHERE (d.sender_id = %s AND d.recipient_id = %s)
               OR (d.sender_id = %s AND d.recipient_id = %s)
            ORDER BY d.id DESC
            LIMIT 100
            """,
            (me_id, tid, tid, me_id),
        ).fetchall()

        conn.execute(
            "UPDATE dms SET read_at = NOW() WHERE recipient_id = %s AND sender_id = %s AND read_at IS NULL",
            (me_id, tid),
        )
        conn.commit()

    # index.html ka DM list plain array expect karta hai.
    return [dict(r) for r in reversed(rows)]


@router.post("/dm/{username}", status_code=status.HTTP_201_CREATED)
async def send_dm(username: str, payload: MessageCreate, user: dict = Depends(get_current_user)):
    result = await asyncio.to_thread(_save_dm, user["id"], user["username"], username, payload.content)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])

    await _deliver_dm(result)
    return {
        "message": {
            "sender": user["username"],
            "body": result["body"],
            "created_at": result["created_at"],
        }
    }


# ---------------- ADMIN: BLUE TICK ----------------

@router.post("/admin/verify/{username}")
def set_verified(username: str, payload: VerifyPayload, user: dict = Depends(get_current_user)):
    if not _is_admin_username(user["username"]):
        raise HTTPException(status_code=403, detail="Sirf admin verify kar sakta hai")

    with get_conn() as conn:
        target = _lookup_user(conn, username)
        if not target:
            raise HTTPException(status_code=404, detail="User nahi mila")
        conn.execute("UPDATE users SET verified = %s WHERE id = %s", (payload.verified, target["id"]))
        conn.commit()
    return {"username": target["username"], "verified": payload.verified}


# ---------------- LIVE DM + CALL SIGNALING ----------------

async def _relay_signal(user: dict, data: dict):
    """Call signaling (ring, offer, answer, candidate, decline, end) ko sirf receiver ko bhejo."""
    signal = data.get("data")
    if not isinstance(signal, dict) or str(signal.get("type", "")) not in ALLOWED_SIGNAL_TYPES:
        return

    target = await asyncio.to_thread(_find_user, str(data.get("to", "")))
    if not target:
        return

    payload = {
        "type": "signal",
        "from": user["username"],
        "kind": str(data.get("kind") or "voice")[:10],
        "data": signal,
    }
    for sock in list(ws_clients.get(target["id"], set())):
        try:
            await sock.send_json(payload)
        except Exception:
            ws_clients.get(target["id"], set()).discard(sock)


@router.websocket("/ws/{token}")
async def dm_socket(websocket: WebSocket, token: str):
    user = await asyncio.to_thread(_user_from_token, token)
    if not user:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    uid = user["id"]
    ws_clients.setdefault(uid, set()).add(websocket)

    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue

            if data.get("type") == "signal":
                await _relay_signal(user, data)
                continue

            result = await asyncio.to_thread(
                _save_dm,
                uid,
                user["username"],
                str(data.get("to", "")),
                str(data.get("body", "")),
            )
            if not result["ok"]:
                await websocket.send_json({"error": result["error"]})
                continue

            await _deliver_dm(result)

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        sockets = ws_clients.get(uid)
        if sockets:
            sockets.discard(websocket)
            if not sockets:
                ws_clients.pop(uid, None)
