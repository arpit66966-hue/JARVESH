# chat_module.py
import os, re, json, secrets, hashlib
import psycopg
from psycopg import errors as pgerrors
from psycopg.rows import dict_row
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Header
from pydantic import BaseModel

DATABASE_URL = os.getenv("DATABASE_URL", "")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "").strip().lower()
MAX_AVATAR_CHARS = 300_000
MAX_POST_IMAGE_CHARS = 1_500_000

router = APIRouter(prefix="/api")
online = {}  # user_id -> WebSocket


# ---------------- DATABASE (Neon Postgres) ----------------

def db():
    if not DATABASE_URL:
        raise HTTPException(500, "DATABASE_URL set nahi hai")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def run(sql, params=None, one=False, all_=False):
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            if one:
                return cur.fetchone()
            if all_:
                return cur.fetchall()
    return None


SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users(
        id SERIAL PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        display_name TEXT NOT NULL,
        bio TEXT NOT NULL DEFAULT '',
        avatar TEXT NOT NULL DEFAULT '',
        verified BOOLEAN NOT NULL DEFAULT FALSE,
        pw_salt TEXT NOT NULL,
        pw_hash TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    """CREATE TABLE IF NOT EXISTS sessions(
        token TEXT PRIMARY KEY,
        user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    """CREATE TABLE IF NOT EXISTS follows(
        follower_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        followee_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        PRIMARY KEY(follower_id, followee_id))""",
    """CREATE TABLE IF NOT EXISTS messages(
        id SERIAL PRIMARY KEY,
        sender_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        receiver_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        body TEXT NOT NULL,
        is_read BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    """CREATE TABLE IF NOT EXISTS notifications(
        id SERIAL PRIMARY KEY,
        user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        actor_id INT REFERENCES users(id) ON DELETE SET NULL,
        kind TEXT NOT NULL DEFAULT 'follow',
        is_read BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    """CREATE TABLE IF NOT EXISTS posts(
        id SERIAL PRIMARY KEY,
        author_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        tag TEXT NOT NULL DEFAULT 'Log',
        body TEXT NOT NULL DEFAULT '',
        image TEXT NOT NULL DEFAULT '',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    """CREATE TABLE IF NOT EXISTS post_likes(
        post_id INT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        PRIMARY KEY(post_id, user_id))""",
]


def init_db():
    with db() as conn:
        for stmt in SCHEMA:
            conn.execute(stmt)


if DATABASE_URL:
    try:
        init_db()
    except Exception as e:
        print("Chat DB init failed:", e)


# ---------------- HELPERS ----------------

def norm(value: str) -> str:
    return value.strip().lower()


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
    return salt, h


def me_from(authorization):
    token = (authorization or "").removeprefix("Bearer ").strip()
    row = run("""SELECT u.id, u.username, u.display_name, u.verified
                 FROM sessions s JOIN users u ON u.id = s.user_id
                 WHERE s.token = %s""", (token,), one=True)
    if not row:
        raise HTTPException(401, "Login karo pehle")
    return row


def get_user(username):
    row = run("""SELECT id, username, display_name, bio, avatar, verified
                 FROM users WHERE username = %s""", (norm(username),), one=True)
    if not row:
        raise HTTPException(404, "User nahi mila")
    return row


async def send_ws(user_id: int, payload: dict):
    ws = online.get(user_id)
    if not ws:
        return
    try:
        await ws.send_text(json.dumps(payload, default=str))
    except Exception:
        pass


# ---------------- MODELS ----------------

class Signup(BaseModel):
    username: str
    password: str
    display_name: str | None = None


class Login(BaseModel):
    username: str
    password: str


class ProfileUpdate(BaseModel):
    display_name: str | None = None
    bio: str | None = None


class AvatarUpdate(BaseModel):
    image: str


class VerifyUpdate(BaseModel):
    username: str
    verified: bool


class PostCreate(BaseModel):
    author: str | None = None
    text: str = ""
    tag: str = "Log"
    image: str | None = None


# ---------------- AUTH ----------------

@router.post("/signup")
def signup(data: Signup):
    username = norm(data.username)
    if not re.fullmatch(r"[a-z0-9_.]{3,20}", username):
        raise HTTPException(400, "Username 3-20 characters, sirf letters, numbers, _ aur .")
    if len(data.password) < 6:
        raise HTTPException(400, "Password kam se kam 6 characters ka ho")
    name = (data.display_name or username).strip()[:30] or username
    salt, h = hash_pw(data.password)
    try:
        run("INSERT INTO users(username, display_name, pw_salt, pw_hash) VALUES(%s,%s,%s,%s)",
            (username, name, salt, h))
    except pgerrors.UniqueViolation:
        raise HTTPException(409, "Ye username pehle se le liya gaya hai")
    return {"ok": True}


@router.post("/login")
def login(data: Login):
    username = norm(data.username)
    row = run("SELECT id, pw_salt, pw_hash FROM users WHERE username = %s", (username,), one=True)
    if not row:
        raise HTTPException(401, "Username ya password galat hai")
    _, h = hash_pw(data.password, row["pw_salt"])
    if not secrets.compare_digest(h, row["pw_hash"]):
        raise HTTPException(401, "Username ya password galat hai")
    token = secrets.token_urlsafe(32)
    run("INSERT INTO sessions(token, user_id) VALUES(%s,%s)", (token, row["id"]))
    return {"token": token, "username": username}


# ---------------- PROFILE ----------------

@router.get("/me")
def me(authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    u = get_user(m["username"])
    return {
        "username": u["username"],
        "display_name": u["display_name"],
        "bio": u["bio"],
        "avatar": u["avatar"],
        "verified": u["verified"],
        "is_admin": u["username"] == ADMIN_USERNAME,
    }


@router.put("/me")
def update_me(data: ProfileUpdate, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    if data.display_name is not None:
        name = data.display_name.strip()[:30]
        if not name:
            raise HTTPException(400, "Naam khali nahi ho sakta")
        run("UPDATE users SET display_name = %s WHERE id = %s", (name, m["id"]))
    if data.bio is not None:
        run("UPDATE users SET bio = %s WHERE id = %s", (data.bio.strip()[:150], m["id"]))
    return {"ok": True}


@router.put("/me/avatar")
def update_avatar(data: AvatarUpdate, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    if not data.image.startswith("data:image/") or len(data.image) > MAX_AVATAR_CHARS:
        raise HTTPException(400, "Photo chhoti aur valid honi chahiye")
    run("UPDATE users SET avatar = %s WHERE id = %s", (data.image, m["id"]))
    return {"ok": True}


@router.get("/profile/{username}")
def profile(username: str, authorization: str | None = Header(default=None)):
    me_row = me_from(authorization)
    u = get_user(username)
    followers = run("SELECT COUNT(*) AS n FROM follows WHERE followee_id = %s", (u["id"],), one=True)["n"]
    following = run("SELECT COUNT(*) AS n FROM follows WHERE follower_id = %s", (u["id"],), one=True)["n"]
    is_following = bool(run("SELECT 1 FROM follows WHERE follower_id = %s AND followee_id = %s",
                            (me_row["id"], u["id"]), one=True))
    return {
        "username": u["username"],
        "display_name": u["display_name"],
        "bio": u["bio"],
        "avatar": u["avatar"],
        "verified": u["verified"],
        "followers": followers,
        "following": following,
        "is_following": is_following,
        "is_me": me_row["id"] == u["id"],
        "online": u["id"] in online,
    }


# ---------------- FOLLOW & NOTIFICATIONS ----------------

@router.post("/follow/{username}")
async def follow(username: str, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    u = get_user(username)
    if u["id"] == m["id"]:
        raise HTTPException(400, "Apne aap ko follow nahi kar sakte")
    inserted = run("""INSERT INTO follows(follower_id, followee_id) VALUES(%s,%s)
                      ON CONFLICT DO NOTHING RETURNING follower_id""", (m["id"], u["id"]), one=True)
    if inserted:
        notif = run("""INSERT INTO notifications(user_id, actor_id, kind)
                     VALUES(%s,%s,'follow') RETURNING id, created_at""", (u["id"], m["id"]), one=True)
        await send_ws(u["id"], {
            "id": notif["id"],
            "type": "follow",
            "from": m["username"],
            "to": u["username"],
            "read": False,
            "time": str(notif["created_at"])[:16],
        })
    return {"ok": True}


@router.post("/unfollow/{username}")
def unfollow(username: str, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    u = get_user(username)
    run("DELETE FROM follows WHERE follower_id = %s AND followee_id = %s", (m["id"], u["id"]))
    return {"ok": True}


@router.get("/follows/{username}")
def follow_list(username: str, kind: str = "followers", authorization: str | None = Header(default=None)):
    me_from(authorization)
    if kind not in ("followers", "following"):
        raise HTTPException(400, "kind followers ya following hona chahiye")
    u = get_user(username)
    if kind == "followers":
        sql = """SELECT x.username, x.display_name, x.avatar, x.verified
                 FROM follows f JOIN users x ON x.id = f.follower_id
                 WHERE f.followee_id = %s ORDER BY x.username"""
    else:
        sql = """SELECT x.username, x.display_name, x.avatar, x.verified
                 FROM follows f JOIN users x ON x.id = f.followee_id
                 WHERE f.follower_id = %s ORDER BY x.username"""
    return run(sql, (u["id"],), all_=True)


@router.get("/notifications")
def get_notifications(authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    rows = run("""
        SELECT n.id, n.kind AS type, n.is_read AS read, n.created_at,
               COALESCE(a.username, 'someone') AS "from"
        FROM notifications n
        LEFT JOIN users a ON a.id = n.actor_id
        WHERE n.user_id = %s
        ORDER BY n.id DESC LIMIT 50
    """, (m["id"],), all_=True)
    for r in rows:
        r["time"] = str(r.pop("created_at"))[:16]
    return {"notifications": rows}


@router.post("/notifications/read")
def mark_notifications_read(authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    run("UPDATE notifications SET is_read = TRUE WHERE user_id = %s AND is_read = FALSE", (m["id"],))
    return {"ok": True}


# ---------------- LOGS / POSTS ----------------

@router.get("/posts")
def list_posts(authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    rows = run("""
        SELECT p.id, u.username AS author, p.tag, p.body AS text, p.image, p.created_at,
               COUNT(pl.user_id) AS likes,
               BOOL_OR(pl.user_id = %s) AS liked_by_me
        FROM posts p
        JOIN users u ON u.id = p.author_id
        LEFT JOIN post_likes pl ON pl.post_id = p.id
        GROUP BY p.id, u.username
        ORDER BY p.id DESC LIMIT 50
    """, (m["id"],), all_=True)
    for r in rows:
        r["time"] = str(r.pop("created_at"))[:16]
    return {"posts": rows}


@router.post("/posts")
def create_post(data: PostCreate, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    text = (data.text or "").strip()[:1000]
    image = (data.image or "").strip()
    if image and (not image.startswith("data:image/") or len(image) > MAX_POST_IMAGE_CHARS):
        raise HTTPException(400, "Image chhoti aur valid honi chahiye")
    if not text and not image:
        raise HTTPException(400, "Post text ya image chahiye")
    tag = (data.tag or "Log").strip()[:20] or "Log"
    row = run("""INSERT INTO posts(author_id, tag, body, image)
                 VALUES(%s,%s,%s,%s) RETURNING id, created_at""",
              (m["id"], tag, text or "(photo log)", image), one=True)
    return {
        "ok": True,
        "post": {
            "id": row["id"],
            "author": m["username"],
            "tag": tag,
            "text": text or "(photo log)",
            "image": image,
            "likes": 0,
            "time": str(row["created_at"])[:16],
        },
    }


@router.post("/posts/{post_id}/like")
def like_post(post_id: int, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    exists = run("SELECT id FROM posts WHERE id = %s", (post_id,), one=True)
    if not exists:
        raise HTTPException(404, "Post nahi mila")
    deleted = run("DELETE FROM post_likes WHERE post_id = %s AND user_id = %s RETURNING post_id",
                  (post_id, m["id"]), one=True)
    if not deleted:
        run("INSERT INTO post_likes(post_id, user_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (post_id, m["id"]))
    likes = run("SELECT COUNT(*) AS n FROM post_likes WHERE post_id = %s", (post_id,), one=True)["n"]
    return {"ok": True, "likes": likes, "liked": not bool(deleted)}


# ---------------- SEARCH & CHATS ----------------

@router.get("/search")
def search(q: str = "", authorization: str | None = Header(default=None)):
    me_row = me_from(authorization)
    term = q.strip().lower()
    if not term:
        return []
    rows = run("""SELECT username, display_name, avatar, verified FROM users
                  WHERE username LIKE %s OR LOWER(display_name) LIKE %s
                  ORDER BY username LIMIT 20""", (f"%{term}%", f"%{term}%"), all_=True)
    return [r for r in rows if r["username"] != me_row["username"]]


@router.get("/chats")
def chats(authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    rows = run("""
        WITH convo AS (
            SELECT CASE WHEN sender_id = %(me)s THEN receiver_id ELSE sender_id END AS other_id,
                   id, body, sender_id
            FROM messages
            WHERE sender_id = %(me)s OR receiver_id = %(me)s
        ),
        lastmsg AS (
            SELECT DISTINCT ON (other_id) other_id, id, body, sender_id
            FROM convo
            ORDER BY other_id, id DESC
        ),
        unread AS (
            SELECT sender_id AS other_id, COUNT(*) AS n
            FROM messages
            WHERE receiver_id = %(me)s AND is_read = FALSE
            GROUP BY sender_id
        )
        SELECT u.id, u.username, u.display_name, u.avatar, u.verified,
               l.body AS last_body,
               (l.sender_id = %(me)s) AS last_mine,
               COALESCE(un.n, 0) AS unread,
               l.id AS lid
        FROM lastmsg l
        JOIN users u ON u.id = l.other_id
        LEFT JOIN unread un ON un.other_id = u.id
        ORDER BY l.id DESC
    """, {"me": m["id"]}, all_=True)

    out = []
    for r in rows:
        uid = r.pop("id")
        r.pop("lid", None)
        r["online"] = uid in online
        out.append(r)
    return out


@router.get("/messages/{username}")
def history(username: str, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    u = get_user(username)
    rows = run("""
        SELECT s.username AS sender, msg.body, msg.created_at
        FROM messages msg JOIN users s ON s.id = msg.sender_id
        WHERE (msg.sender_id = %s AND msg.receiver_id = %s)
           OR (msg.sender_id = %s AND msg.receiver_id = %s)
        ORDER BY msg.id DESC LIMIT 100
    """, (m["id"], u["id"], u["id"], m["id"]), all_=True)
    return list(reversed(rows))


@router.post("/read/{username}")
def mark_read(username: str, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    u = get_user(username)
    run("""UPDATE messages SET is_read = TRUE
           WHERE receiver_id = %s AND sender_id = %s AND is_read = FALSE""", (m["id"], u["id"]))
    return {"ok": True}


# ---------------- ADMIN: BLUE TICK ----------------

@router.post("/admin/verify")
def verify(data: VerifyUpdate, authorization: str | None = Header(default=None)):
    m = me_from(authorization)
    if m["username"] != ADMIN_USERNAME:
        raise HTTPException(403, "Sirf admin blue tick de sakta hai")
    u = get_user(data.username)
    run("UPDATE users SET verified = %s WHERE id = %s", (data.verified, u["id"]))
    return {"ok": True}


# ---------------- LIVE CHAT & CALL SIGNALING ----------------

@router.websocket("/ws/{token}")
async def ws_chat(ws: WebSocket, token: str):
    await ws.accept()
    row = run("""SELECT u.id, u.username FROM sessions s
                 JOIN users u ON u.id = s.user_id WHERE s.token = %s""", (token,), one=True)
    if not row:
        await ws.close(code=4401)
        return
    me_id, me_name = row["id"], row["username"]
    online[me_id] = ws
    try:
        while True:
            data = json.loads(await ws.receive_text())
            to = norm(str(data.get("to", "")))
            if not to:
                continue
            target = run("SELECT id FROM users WHERE username = %s", (to,), one=True)
            if not target:
                await ws.send_text(json.dumps({"error": "User nahi mila"}))
                continue

            call_payload = data.get("call")
            if isinstance(call_payload, dict):
                await send_ws(target["id"], {"from": me_name, "to": to, "call": call_payload})
                continue

            body = str(data.get("body", "")).strip()[:1000]
            if not body:
                continue
            run("INSERT INTO messages(sender_id, receiver_id, body) VALUES(%s,%s,%s)",
                (me_id, target["id"], body))
            msg = {"from": me_name, "to": to, "body": body}
            await send_ws(me_id, msg)
            await send_ws(target["id"], msg)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if online.get(me_id) is ws:
            online.pop(me_id, None)
