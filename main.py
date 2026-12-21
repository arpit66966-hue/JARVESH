import os
import re
import json
import time
import base64
import secrets
import hashlib
from datetime import datetime
from typing import Optional

import cv2
import numpy as np
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, HTTPException, UploadFile, File, WebSocket, WebSocketDisconnect, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# ============================================================
# JARVESH BACKEND
# - Existing assistant command API
# - Plant Doctor image scan API
# - Instagram-style accounts, profiles, follows and private chat
# - Two-person chat rooms with WebSocket signaling for WebRTC
# - Data stored in Postgres (Neon) via DATABASE_URL, so it survives redeploys
# ============================================================

app = FastAPI(title="JARVESH AI", version="2.0")

DATABASE_URL = os.environ["DATABASE_URL"]

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.]{3,30}$")
MAX_MESSAGE_LENGTH = 1000
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
SESSION_DAYS = 30


# ---------------- DATABASE ----------------

class DB:
    """Small wrapper so the route code can use execute().fetchone() like before."""

    def __init__(self):
        self.conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

    def execute(self, sql, params=()):
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self):
        self.conn.commit()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type:
                self.conn.rollback()
            else:
                self.conn.commit()
        finally:
            self.conn.close()


def db_connect():
    return DB()


def init_db():
    con = db_connect()
    try:
        con.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT NOT NULL,
            display_name TEXT NOT NULL DEFAULT '',
            bio TEXT NOT NULL DEFAULT '',
            password_salt BYTEA NOT NULL,
            password_hash BYTEA NOT NULL,
            created_at BIGINT NOT NULL
        )
        """)
        con.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower
        ON users (LOWER(username))
        """)
        con.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at BIGINT NOT NULL,
            created_at BIGINT NOT NULL
        )
        """)
        con.execute("""
        CREATE TABLE IF NOT EXISTS follows (
            follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            following_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at BIGINT NOT NULL,
            PRIMARY KEY (follower_id, following_id),
            CHECK (follower_id != following_id)
        )
        """)
        con.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id SERIAL PRIMARY KEY,
            sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            created_at BIGINT NOT NULL
        )
        """)
        con.execute("""
        CREATE INDEX IF NOT EXISTS idx_messages_pair
        ON messages(sender_id, recipient_id, id)
        """)
    finally:
        con.__exit__(None, None, None)


init_db()


# ---------------- GENERAL HELPERS ----------------

def now_ts():
    return int(time.time())


def public_user(row, con=None):
    data = {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "bio": row["bio"],
    }
    if con is not None:
        data["followers_count"] = con.execute(
            "SELECT COUNT(*) AS c FROM follows WHERE following_id=%s", (row["id"],)
        ).fetchone()["c"]
        data["following_count"] = con.execute(
            "SELECT COUNT(*) AS c FROM follows WHERE follower_id=%s", (row["id"],)
        ).fetchone()["c"]
    return data


def hash_password(password: str, salt: Optional[bytes] = None):
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return salt, digest


def token_digest(token: str):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: int):
    token = secrets.token_urlsafe(36)
    created = now_ts()
    expires = created + SESSION_DAYS * 24 * 60 * 60
    with db_connect() as con:
        con.execute(
            "INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(%s,%s,%s,%s)",
            (token_digest(token), user_id, expires, created),
        )
    return token


def get_current_user(authorization: Optional[str]):
    if not authorization:
        raise HTTPException(status_code=401, detail="Please login first.")
    parts = authorization.strip().split(None, 1)
    token = parts[1].strip() if len(parts) == 2 and parts[0].lower() == "bearer" else ""
    if not token:
        raise HTTPException(status_code=401, detail="Invalid login token.")

    with db_connect() as con:
        row = con.execute("""
            SELECT u.* FROM sessions s
            JOIN users u ON u.id=s.user_id
            WHERE s.token_hash=%s AND s.expires_at>%s
        """, (token_digest(token), now_ts())).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="Session expired. Please login again.")
    return dict(row)


def require_text(value, field, max_length, allow_empty=False):
    value = str(value or "").strip()
    if not value and not allow_empty:
        raise HTTPException(status_code=400, detail=f"{field} is required.")
    if len(value) > max_length:
        raise HTTPException(status_code=400, detail=f"{field} is too long.")
    return value


# ---------------- REQUEST MODELS ----------------

class CommandRequest(BaseModel):
    command: str = Field(default="", max_length=2000)


class SignupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=50)


class LoginRequest(BaseModel):
    username: str
    password: str


class ProfileRequest(BaseModel):
    display_name: str = Field(default="", max_length=50)
    bio: str = Field(default="", max_length=250)


class MessageRequest(BaseModel):
    recipient: str = Field(min_length=3, max_length=30)
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)


# ---------------- BASIC JARVESH COMMANDS ----------------

@app.get("/")
async def root():
    return {
        "name": "JARVESH AI",
        "status": "online",
        "message": "JARVESH backend is running.",
        "api": ["/api/command", "/api/plant-scan", "/api/ig"],
    }


@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat() + "Z"}


@app.post("/api/command")
async def command_api(payload: CommandRequest):
    command = payload.command.strip()
    c = command.lower().strip()

    if not c:
        return {"reply": "Please type a command."}

    if c in ("help", "commands"):
        reply = (
            "Available commands: help, namaste, how are you, your name, creator, "
            "time, date, open youtube, open google, open github, open chatgpt, "
            "search [topic], joke, clear chat, smart memory, study mode."
        )
    elif c in ("namaste", "hello", "hi", "hey"):
        reply = "Namaste! Main JARVESH hoon. Bataiye, main kya help kar sakta hoon?"
    elif c in ("how are you", "how are you jarvesh"):
        reply = "I am working properly. Thank you for asking!"
    elif c in ("your name", "name"):
        reply = "My name is JARVESH."
    elif c in ("creator", "who created you", "who made you"):
        reply = "I was created by Arpit Shukla."
    elif c in ("helper", "who is your helper"):
        reply = "My helper is Vinayak Mishra."
    elif c == "time":
        reply = "The current server time is " + datetime.now().strftime("%I:%M %p")
    elif c == "date":
        reply = "Today's date is " + datetime.now().strftime("%d %B %Y")
    elif c in ("open youtube", "youtube"):
        reply = "OPEN_URL:https://www.youtube.com"
    elif c in ("open google", "google"):
        reply = "OPEN_URL:https://www.google.com"
    elif c in ("open github", "github"):
        reply = "OPEN_URL:https://github.com"
    elif c in ("open chatgpt", "chatgpt"):
        reply = "OPEN_URL:https://chatgpt.com"
    elif c.startswith("search "):
        query = command[7:].strip()
        reply = "OPEN_URL:https://www.google.com/search?q=" + __import__("urllib.parse").parse.quote(query)
    elif c in ("joke", "tell me a joke"):
        reply = "Why did the computer go to the doctor? Because it had a virus!"
    elif c == "clear chat":
        reply = "CLEAR_CHAT"
    elif c.startswith("remember "):
        reply = "SAVE_MEMORY:" + command[9:].strip()
    elif c in ("show memory", "what do you remember"):
        reply = "GET_MEMORY"
    elif c.startswith("alarm "):
        try:
            minutes = float(c.split()[1])
            reply = f"SET_ALARM:{minutes}" if 0 < minutes <= 10080 else "Please choose an alarm between 1 minute and 7 days."
        except Exception:
            reply = "Use alarm followed by minutes. Example: alarm 5"
    elif c.startswith("study mode"):
        reply = "Study Mode is ready. Ask a question in simple language."
    else:
        reply = (
            "I can help with commands such as help, time, date, creator, "
            "open youtube, search [topic], joke, and study mode."
        )

    return {"reply": reply}


# ---------------- PLANT DOCTOR ----------------

@app.post("/api/plant-scan")
async def plant_scan(file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload an image file.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded image is empty.")
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image must be under 8 MB.")

    image_array = np.frombuffer(contents, dtype=np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="Could not read this image.")

    # Work on a resized copy to keep processing quick on free hosting.
    height, width = image.shape[:2]
    scale = min(1.0, 1200 / max(height, width))
    if scale < 1:
        image = cv2.resize(image, (int(width * scale), int(height * scale)))
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

    # Broad visual colour ranges only. These are observations, not diagnosis.
    yellow_mask = cv2.inRange(hsv, np.array([15, 45, 55]), np.array([38, 255, 255]))
    brown_mask = cv2.inRange(hsv, np.array([5, 35, 20]), np.array([25, 255, 170]))

    # Ignore tiny speckles to make the overlay more readable.
    kernel = np.ones((5, 5), np.uint8)
    yellow_mask = cv2.morphologyEx(yellow_mask, cv2.MORPH_OPEN, kernel)
    brown_mask = cv2.morphologyEx(brown_mask, cv2.MORPH_OPEN, kernel)

    total_pixels = image.shape[0] * image.shape[1]
    yellow_pixels = cv2.countNonZero(yellow_mask)
    brown_pixels = cv2.countNonZero(brown_mask)
    yellow_percent = round(yellow_pixels / total_pixels * 100, 2)
    brown_percent = round(brown_pixels / total_pixels * 100, 2)

    marked = image.copy()
    yellow_contours, _ = cv2.findContours(yellow_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    brown_contours, _ = cv2.findContours(brown_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    for contour in yellow_contours:
        if cv2.contourArea(contour) >= 80:
            x, y, w, h = cv2.boundingRect(contour)
            cv2.rectangle(marked, (x, y), (x + w, y + h), (0, 255, 255), 2)
            cv2.putText(marked, "Yellow area", (x, max(18, y - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)

    for contour in brown_contours:
        if cv2.contourArea(contour) >= 80:
            x, y, w, h = cv2.boundingRect(contour)
            cv2.rectangle(marked, (x, y), (x + w, y + h), (30, 100, 190), 2)
            cv2.putText(marked, "Brown area", (x, max(18, y - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (30, 100, 190), 1)

    ok, encoded = cv2.imencode(".jpg", marked, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    if not ok:
        raise HTTPException(status_code=500, detail="Could not create the scan preview.")

    if yellow_percent < 0.5 and brown_percent < 0.5:
        observation = "Very little yellow or brown colour was detected."
    else:
        observation = "Yellow and/or brown colour regions were detected. Check the marked image."

    report = (
        "JARVESH PLANT DOCTOR - VISUAL OBSERVATION\n\n"
        f"Yellow-coloured area detected: {yellow_percent}%\n"
        f"Brown-coloured area detected: {brown_percent}%\n\n"
        f"{observation}\n\n"
        "Care checklist:\n"
        "1. Check whether the soil is too dry or staying waterlogged.\n"
        "2. Make sure the plant receives suitable light for its species.\n"
        "3. Check the underside of leaves for visible pests.\n"
        "4. Remove only fully dry leaves using clean gardening tools.\n"
        "5. Compare changes over several days and ask a local gardening expert if the plant keeps worsening.\n\n"
        "Important: This is colour-based image analysis, not a confirmed plant disease diagnosis."
    )

    return {
        "report": report,
        "yellow_percent": yellow_percent,
        "brown_percent": brown_percent,
        "image": base64.b64encode(encoded.tobytes()).decode("ascii"),
    }


# ---------------- JARVESH IG AUTH ----------------

@app.post("/api/ig/signup")
async def ig_signup(payload: SignupRequest):
    username = payload.username.strip()
    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(status_code=400, detail="Username must be 3-30 characters and use letters, numbers, dot or underscore.")

    display_name = payload.display_name.strip() or username
    salt, password_hash = hash_password(payload.password)

    try:
        with db_connect() as con:
            cur = con.execute(
                "INSERT INTO users(username,display_name,bio,password_salt,password_hash,created_at) "
                "VALUES(%s,%s,%s,%s,%s,%s) RETURNING id",
                (username, display_name, "", salt, password_hash, now_ts()),
            )
            user_id = cur.fetchone()["id"]
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail="That username is already taken.")

    token = create_session(user_id)
    with db_connect() as con:
        user = con.execute("SELECT * FROM users WHERE id=%s", (user_id,)).fetchone()
        return {"token": token, "user": public_user(user, con)}


@app.post("/api/ig/login")
async def ig_login(payload: LoginRequest):
    username = payload.username.strip()
    with db_connect() as con:
        user = con.execute(
            "SELECT * FROM users WHERE LOWER(username)=LOWER(%s)", (username,)
        ).fetchone()

    if not user:
        raise HTTPException(status_code=401, detail="Incorrect username or password.")

    _, candidate = hash_password(payload.password, bytes(user["password_salt"]))
    if not secrets.compare_digest(candidate, bytes(user["password_hash"])):
        raise HTTPException(status_code=401, detail="Incorrect username or password.")

    token = create_session(user["id"])
    with db_connect() as con:
        fresh = con.execute("SELECT * FROM users WHERE id=%s", (user["id"],)).fetchone()
        return {"token": token, "user": public_user(fresh, con)}


@app.post("/api/ig/logout")
async def ig_logout(authorization: Optional[str] = Header(default=None)):
    parts = (authorization or "").strip().split(None, 1)
    token = parts[1].strip() if len(parts) == 2 and parts[0].lower() == "bearer" else ""
    if token:
        with db_connect() as con:
            con.execute("DELETE FROM sessions WHERE token_hash=%s", (token_digest(token),))
    return {"ok": True}


@app.get("/api/ig/me")
async def ig_me(authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    with db_connect() as con:
        user = con.execute("SELECT * FROM users WHERE id=%s", (current["id"],)).fetchone()
        return {"user": public_user(user, con)}


@app.get("/api/ig/profile")
async def ig_get_my_profile(authorization: Optional[str] = Header(default=None)):
    return await ig_me(authorization)


@app.put("/api/ig/profile")
async def ig_update_profile(payload: ProfileRequest, authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    display_name = payload.display_name.strip() or current["username"]
    bio = payload.bio.strip()
    with db_connect() as con:
        con.execute(
            "UPDATE users SET display_name=%s,bio=%s WHERE id=%s",
            (display_name, bio, current["id"]),
        )
        user = con.execute("SELECT * FROM users WHERE id=%s", (current["id"],)).fetchone()
        return {"user": public_user(user, con)}


# ---------------- IG SEARCH / FOLLOW / PROFILES ----------------

@app.get("/api/ig/search")
async def ig_search(q: str = "", authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    q = q.strip()
    if not q:
        return {"users": []}
    if len(q) > 50:
        raise HTTPException(status_code=400, detail="Search text is too long.")

    pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    with db_connect() as con:
        rows = con.execute("""
            SELECT * FROM users
            WHERE id != %s AND (username ILIKE %s OR display_name ILIKE %s)
            ORDER BY LOWER(username) LIMIT 30
        """, (current["id"], pattern, pattern)).fetchall()
        return {"users": [public_user(row, con) for row in rows]}


@app.get("/api/ig/profile/{username}")
async def ig_public_profile(username: str, authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    with db_connect() as con:
        user = con.execute(
            "SELECT * FROM users WHERE LOWER(username)=LOWER(%s)", (username,)
        ).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        result = public_user(user, con)
        result["is_following"] = bool(con.execute(
            "SELECT 1 FROM follows WHERE follower_id=%s AND following_id=%s",
            (current["id"], user["id"]),
        ).fetchone())
        return {"user": result}


@app.post("/api/ig/follow/{username}")
async def ig_follow(username: str, authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    with db_connect() as con:
        target = con.execute(
            "SELECT id FROM users WHERE LOWER(username)=LOWER(%s)", (username,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")
        if target["id"] == current["id"]:
            raise HTTPException(status_code=400, detail="You cannot follow yourself.")
        con.execute(
            "INSERT INTO follows(follower_id,following_id,created_at) VALUES(%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            (current["id"], target["id"], now_ts()),
        )
    return {"ok": True, "following": True}


@app.delete("/api/ig/follow/{username}")
async def ig_unfollow(username: str, authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    with db_connect() as con:
        target = con.execute(
            "SELECT id FROM users WHERE LOWER(username)=LOWER(%s)", (username,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")
        con.execute(
            "DELETE FROM follows WHERE follower_id=%s AND following_id=%s",
            (current["id"], target["id"]),
        )
    return {"ok": True, "following": False}


@app.get("/api/ig/followers/{username}")
async def ig_followers(username: str, authorization: Optional[str] = Header(default=None)):
    get_current_user(authorization)
    with db_connect() as con:
        user = con.execute("SELECT id FROM users WHERE LOWER(username)=LOWER(%s)", (username,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        rows = con.execute("""
            SELECT u.* FROM follows f JOIN users u ON u.id=f.follower_id
            WHERE f.following_id=%s ORDER BY f.created_at DESC
        """, (user["id"],)).fetchall()
        return {"users": [public_user(row) for row in rows]}


@app.get("/api/ig/following/{username}")
async def ig_following(username: str, authorization: Optional[str] = Header(default=None)):
    get_current_user(authorization)
    with db_connect() as con:
        user = con.execute("SELECT id FROM users WHERE LOWER(username)=LOWER(%s)", (username,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found.")
        rows = con.execute("""
            SELECT u.* FROM follows f JOIN users u ON u.id=f.following_id
            WHERE f.follower_id=%s ORDER BY f.created_at DESC
        """, (user["id"],)).fetchall()
        return {"users": [public_user(row) for row in rows]}


# ---------------- IG PRIVATE MESSAGES ----------------

@app.get("/api/ig/conversations")
async def ig_conversations(authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    with db_connect() as con:
        rows = con.execute("""
            SELECT DISTINCT u.* FROM messages m
            JOIN users u ON u.id=CASE
                WHEN m.sender_id=%s THEN m.recipient_id
                ELSE m.sender_id END
            WHERE m.sender_id=%s OR m.recipient_id=%s
            ORDER BY u.username
        """, (current["id"], current["id"], current["id"])).fetchall()
        return {"conversations": [public_user(row) for row in rows]}


@app.get("/api/ig/messages/{username}")
async def ig_get_messages(username: str, authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    with db_connect() as con:
        other = con.execute(
            "SELECT id FROM users WHERE LOWER(username)=LOWER(%s)", (username,)
        ).fetchone()
        if not other:
            raise HTTPException(status_code=404, detail="User not found.")

        rows = con.execute("""
            SELECT m.id,m.content,m.created_at,s.username AS sender_username,
                   r.username AS recipient_username
            FROM messages m
            JOIN users s ON s.id=m.sender_id
            JOIN users r ON r.id=m.recipient_id
            WHERE (m.sender_id=%s AND m.recipient_id=%s)
               OR (m.sender_id=%s AND m.recipient_id=%s)
            ORDER BY m.id ASC LIMIT 300
        """, (current["id"], other["id"], other["id"], current["id"])).fetchall()

        messages = []
        for row in rows:
            messages.append({
                "id": row["id"],
                "sender_username": row["sender_username"],
                "recipient_username": row["recipient_username"],
                "content": row["content"],
                "message": row["content"],
                "created_at": row["created_at"],
                "time": datetime.fromtimestamp(row["created_at"]).strftime("%H:%M"),
            })
        return {"messages": messages}


@app.post("/api/ig/messages")
async def ig_send_message(payload: MessageRequest, authorization: Optional[str] = Header(default=None)):
    current = get_current_user(authorization)
    recipient_name = payload.recipient.strip()
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    with db_connect() as con:
        recipient = con.execute(
            "SELECT id FROM users WHERE LOWER(username)=LOWER(%s)", (recipient_name,)
        ).fetchone()
        if not recipient:
            raise HTTPException(status_code=404, detail="Recipient not found.")
        if recipient["id"] == current["id"]:
            raise HTTPException(status_code=400, detail="You cannot message yourself.")
        cur = con.execute(
            "INSERT INTO messages(sender_id,recipient_id,content,created_at) VALUES(%s,%s,%s,%s) RETURNING id",
            (current["id"], recipient["id"], content, now_ts()),
        )
        message_id = cur.fetchone()["id"]
        return {"ok": True, "message_id": message_id}


# ---------------- TWO-PERSON CHAT ROOMS + WEBSOCKET ----------------

ROOMS = {}
ROOM_LOCK = asyncio.Lock()
ROOM_MAX_USERS = 2
ROOM_TTL_SECONDS = 24 * 60 * 60


def clean_old_rooms():
    cutoff = time.time() - ROOM_TTL_SECONDS
    for rid in list(ROOMS):
        room = ROOMS[rid]
        if room.get("created", 0) < cutoff and not room.get("clients"):
            ROOMS.pop(rid, None)


@app.post("/api/room/create")
async def create_room():
    async with ROOM_LOCK:
        clean_old_rooms()
        room_id = secrets.token_urlsafe(7).replace("-", "").replace("_", "")[:10]
        while room_id in ROOMS:
            room_id = secrets.token_urlsafe(7).replace("-", "").replace("_", "")[:10]
        ROOMS[room_id] = {"created": time.time(), "clients": [], "messages": []}
    return {"room_id": room_id}


@app.get("/api/room/{room_id}")
async def check_room(room_id: str):
    if not re.fullmatch(r"[A-Za-z0-9]{6,32}", room_id):
        raise HTTPException(status_code=400, detail="Invalid room ID.")
    room = ROOMS.get(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    return {"room_id": room_id, "users": len(room["clients"]), "max_users": ROOM_MAX_USERS}


async def room_broadcast(room_id, data, exclude=None):
    room = ROOMS.get(room_id)
    if not room:
        return
    stale = []
    for ws in list(room["clients"]):
        if ws is exclude:
            continue
        try:
            await ws.send_json(data)
        except Exception:
            stale.append(ws)
    for ws in stale:
        if ws in room["clients"]:
            room["clients"].remove(ws)


@app.websocket("/ws/room/{room_id}")
async def room_websocket(websocket: WebSocket, room_id: str):
    if not re.fullmatch(r"[A-Za-z0-9]{6,32}", room_id):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    async with ROOM_LOCK:
        room = ROOMS.get(room_id)
        if room is None:
            await websocket.send_json({"type": "error", "message": "Room not found."})
            await websocket.close(code=1008)
            return
        if len(room["clients"]) >= ROOM_MAX_USERS:
            await websocket.send_json({"type": "room_full"})
            await websocket.close(code=1008)
            return
        room["clients"].append(websocket)
        count = len(room["clients"])
        caller = count == 1
        history = list(room["messages"][-100:])

    try:
        await websocket.send_json({"type": "history", "messages": history})
        await room_broadcast(room_id, {"type": "presence", "count": count, "caller": caller})

        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue
            kind = data.get("type")

            if kind == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if kind == "message":
                username = str(data.get("username") or "Guest").strip()[:30] or "Guest"
                message = str(data.get("message") or "").strip()
                if not message:
                    continue
                message = message[:MAX_MESSAGE_LENGTH]
                item = {
                    "type": "message",
                    "username": username,
                    "message": message,
                    "time": datetime.now().strftime("%H:%M"),
                }
                room = ROOMS.get(room_id)
                if room is not None:
                    room["messages"].append(item)
                    room["messages"] = room["messages"][-100:]
                await room_broadcast(room_id, item)

            elif kind == "signal":
                signal_data = data.get("data")
                if isinstance(signal_data, dict):
                    # Only pass the WebRTC signaling payload to the other room member.
                    await room_broadcast(room_id, {"type": "signal", "data": signal_data}, exclude=websocket)

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        async with ROOM_LOCK:
            room = ROOMS.get(room_id)
            if room and websocket in room["clients"]:
                room["clients"].remove(websocket)
                count = len(room["clients"])
            else:
                count = 0
        await room_broadcast(room_id, {"type": "presence", "count": count, "caller": False})
        if count == 0:
            # Keep the room briefly available for a reconnect; it will be cleaned later.
            pass


# ---------------- STARTUP ----------------

@app.on_event("startup")
async def startup_message():
    print("JARVESH backend started.")
    print("Database: Postgres (DATABASE_URL)")
    print("API ready: /api/command, /api/plant-scan, /api/ig, /api/room")
