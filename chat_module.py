# chat_module.py
import os, re, sqlite3, secrets, hashlib, json
from contextlib import closing
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Header
from pydantic import BaseModel

DB_PATH = os.getenv("CHAT_DB", "chat.db")
router = APIRouter(prefix="/api")
online = {}  # user_id -> WebSocket


def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with closing(db()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL COLLATE NOCASE,
            display_name TEXT,
            pw_salt TEXT NOT NULL,
            pw_hash TEXT NOT NULL,
            searchable INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        c.commit()


init_db()


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
    return salt, h


def user_from_token(token):
    with closing(db()) as c:
        row = c.execute(
            "SELECT u.id, u.username FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
            (token,)).fetchone()
    if not row:
        raise HTTPException(401, "Login karo pehle")
    return row["id"], row["username"]


class Signup(BaseModel):
    username: str
    password: str
    display_name: str | None = None


class Login(BaseModel):
    username: str
    password: str


@router.post("/signup")
def signup(data: Signup):
    if not re.fullmatch(r"[A-Za-z0-9_.]{3,20}", data.username):
        raise HTTPException(400, "Username 3-20 characters, sirf letters, numbers, _ aur .")
    if len(data.password) < 6:
        raise HTTPException(400, "Password kam se kam 6 characters ka ho")
    salt, h = hash_pw(data.password)
    try:
        with closing(db()) as c:
            c.execute("INSERT INTO users(username, display_name, pw_salt, pw_hash) VALUES(?,?,?,?)",
                      (data.username, data.display_name or data.username, salt, h))
            c.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Ye username pehle se le liya gaya hai")
    return {"ok": True}


@router.post("/login")
def login(data: Login):
    with closing(db()) as c:
        u = c.execute("SELECT id, pw_salt, pw_hash FROM users WHERE username = ?",
                      (data.username,)).fetchone()
        if not u:
            raise HTTPException(401, "Username ya password galat hai")
        _, h = hash_pw(data.password, u["pw_salt"])
        if not secrets.compare_digest(h, u["pw_hash"]):
            raise HTTPException(401, "Username ya password galat hai")
        token = secrets.token_urlsafe(32)
        c.execute("INSERT INTO sessions(token, user_id) VALUES(?,?)", (token, u["id"]))
        c.commit()
    return {"token": token}


@router.get("/search")
def search(q: str, authorization: str = Header(...)):
    user_from_token(authorization.removeprefix("Bearer ").strip())
    with closing(db()) as c:
        rows = c.execute(
            "SELECT username, display_name FROM users WHERE searchable = 1 AND username LIKE ? LIMIT 20",
            (f"%{q}%",)).fetchall()
    return [dict(r) for r in rows]


@router.get("/messages/{username}")
def history(username: str, authorization: str = Header(...)):
    me, _ = user_from_token(authorization.removeprefix("Bearer ").strip())
    with closing(db()) as c:
        other = c.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if not other:
            raise HTTPException(404, "User nahi mila")
        rows = c.execute("""
            SELECT u.username AS sender, m.body, m.created_at
            FROM messages m JOIN users u ON u.id = m.sender_id
            WHERE (m.sender_id=? AND m.receiver_id=?) OR (m.sender_id=? AND m.receiver_id=?)
            ORDER BY m.id DESC LIMIT 50""", (me, other["id"], other["id"], me)).fetchall()
    return [dict(r) for r in reversed(rows)]


@router.websocket("/ws/{token}")
async def ws_chat(ws: WebSocket, token: str):
    await ws.accept()
    try:
        me, _ = user_from_token(token)
    except HTTPException:
        await ws.close(code=4401)
        return
    online[me] = ws
    try:
        while True:
            data = json.loads(await ws.receive_text())
            body = str(data.get("body", "")).strip()[:1000]
            if not body:
                continue
            with closing(db()) as c:
                r = c.execute("SELECT id FROM users WHERE username = ?", (data.get("to", ""),)).fetchone()
                if not r:
                    await ws.send_text(json.dumps({"error": "User nahi mila"}))
                    continue
                c.execute("INSERT INTO messages(sender_id, receiver_id, body) VALUES(?,?,?)",
                          (me, r["id"], body))
                c.commit()
            msg = json.dumps({"from": me, "to": data["to"], "body": body})
            await ws.send_text(msg)
            if r["id"] in online:
                await online[r["id"]].send_text(msg)
    except WebSocketDisconnect:
        pass
    finally:
        online.pop(me, None)
