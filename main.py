import base64
import datetime
import json
import os
import secrets
import string
from pathlib import Path
from typing import Dict
from zoneinfo import ZoneInfo

import cv2
import numpy as np

from fastapi import FastAPI, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from games import router as games_router
from parkour import router as parkour_router
from chat_module import router as chat_router, init_db
from race import router as race_router


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="JARVESH")

# External / doosri website se access ke liye CORS (apni domain env ya list mein add karein)
raw_origins = (os.getenv("ALLOWED_ORIGINS") or "").strip()
if raw_origins:
    ALLOWED_ORIGINS = [o.strip() for o in raw_origins.split(",") if o.strip()]
else:
    ALLOWED_ORIGINS = [
        "https://jarvesh.onrender.com",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(games_router)
app.include_router(parkour_router)
app.include_router(chat_router)
app.include_router(race_router)


def ensure_social_schema() -> None:
    """Repair legacy Neon/Postgres columns if chat_module.init_db() missed them."""
    db_url = (os.getenv("DATABASE_URL") or "").strip()
    if not db_url:
        return
    try:
        import psycopg
    except Exception:
        return

    statements = [
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS user_id INTEGER",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS image TEXT",
        "ALTER TABLE posts ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        "CREATE INDEX IF NOT EXISTS idx_posts_user_id ON posts(user_id)",
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'posts' AND column_name = 'author_id'
            ) THEN
                EXECUTE 'UPDATE posts SET user_id = author_id WHERE user_id IS NULL';
            ELSIF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'posts' AND column_name = 'owner_id'
            ) THEN
                EXECUTE 'UPDATE posts SET user_id = owner_id WHERE user_id IS NULL';
            END IF;
        END $$;
        """,
    ]

    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            for stmt in statements:
                try:
                    cur.execute(stmt)
                except Exception as e:
                    print("schema repair skip:", repr(e))


try:
    init_db()
    ensure_social_schema()
    print("init_db OK")
except Exception as e:
    print("init_db failed:", repr(e))

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class Command(BaseModel):
    command: str


def detect_language(text: str) -> str:
    if any("\u0900" <= char <= "\u097F" for char in text):
        return "hi"
    hinglish_words = {
        "hai", "kya", "kaise", "mera", "tum", "batao",
        "kar", "chahiye", "nahi", "haan"
    }
    words = text.lower().split()
    if any(word in hinglish_words for word in words):
        return "hinglish"
    return "en"


def answer(raw: str) -> str:
    text = raw.lower().strip()
    lang = detect_language(raw)

    if not text:
        return "Please type something."
    if text in ["hi", "hello", "hey", "namaste"]:
        if lang == "hi":
            return "नमस्ते! मैं JARVESH हूँ।"
        if lang == "hinglish":
            return "Namaste! Main JARVESH hoon."
        return "Hello! I am JARVESH."
    if "creator" in text or "who created you" in text or "kisne banaya" in text:
        return "I was created by Arpit Shukla. My helper is Vinayak Mishra."
    if "helper" in text:
        return "My helper is Vinayak Mishra."
    if "your name" in text or "tumhara naam" in text:
        return "My name is JARVESH."
    if "how are you" in text or "kaise ho" in text:
        return "I am working perfectly!"
    if "time" in text or "samay" in text:
        now = datetime.datetime.now(ZoneInfo("Asia/Kolkata"))
        return "Current time is " + now.strftime("%I:%M %p")
    if "date" in text or "tarikh" in text:
        now = datetime.datetime.now(ZoneInfo("Asia/Kolkata"))
        return "Today's date is " + now.strftime("%d-%m-%Y")
    if "thank" in text or "shukriya" in text:
        return "You're welcome!"
    if "joke" in text or "jokes" in text:
        return "Why did the computer go to the doctor? Because it had a virus!"
    if text.startswith("remember "):
        return "Memory feature is handled by your browser."
    if "parkour" in text:
        return "Parkour Rush (Endless mode, Solo & Multiplayer, 1 min to 10 hr): open /parkour"
    if "race" in text:
        return (
            "3D Race (Solo ya Multiplayer, 2-100 players, bots, laps, 1st/3rd person camera): "
            "open /static/race.html"
        )
    if "games" in text or "game" in text:
        return (
            "Available games: Tic Tac Toe, Connect Four, Rock Paper Scissors, "
            "Chess, Hangman, Number Guess, Parkour Rush, 3D Race. Open them here: /games "
            "(Solo ya Multiplayer dono available hain)."
        )
    if "help" in text:
        return "I can tell time and date, open websites, answer basic questions, scan plants and help with chat rooms."
    if "youtube" in text:
        return "Opening YouTube: https://www.youtube.com"
    if "google" in text:
        return "Opening Google: https://www.google.com"
    if "github" in text:
        return "Opening GitHub: https://github.com"
    if "good morning" in text:
        return "Good morning!"
    if "good night" in text:
        return "Good night!"
    return "I am JARVESH. Please try another command."


rooms = {}
MAX_ROOM_USERS = 2
MAX_CHAT_MESSAGES = 100
MAX_USERNAME_LENGTH = 30
MAX_MESSAGE_LENGTH = 1000


def create_room_id() -> str:
    characters = string.ascii_letters + string.digits
    return "".join(secrets.choice(characters) for _ in range(12))


async def send_to_room(room: dict, payload: dict, exclude: WebSocket = None):
    dead_connections = []
    for connection in list(room["connections"]):
        if connection is exclude:
            continue
        try:
            await connection.send_json(payload)
        except Exception:
            dead_connections.append(connection)
    for connection in dead_connections:
        if connection in room["connections"]:
            room["connections"].remove(connection)


@app.post("/api/room/create")
async def create_room():
    room_id = create_room_id()
    while room_id in rooms:
        room_id = create_room_id()
    rooms[room_id] = {"messages": [], "connections": []}
    return {"success": True, "room_id": room_id, "room_link": f"/?room={room_id}"}


@app.get("/api/room/{room_id}")
async def get_room(room_id: str):
    room = rooms.get(room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    return {"success": True, "room_id": room_id, "messages": room["messages"]}


@app.websocket("/ws/room/{room_id}")
async def room_websocket(websocket: WebSocket, room_id: str):
    room = rooms.get(room_id)
    if room is None:
        await websocket.close(code=1008, reason="Room not found")
        return
    await websocket.accept()
    if len(room["connections"]) >= MAX_ROOM_USERS:
        await websocket.send_json({"type": "room_full", "message": "This room already has two connected users."})
        await websocket.close(code=1008, reason="Room is full")
        return
    room["connections"].append(websocket)
    try:
        await websocket.send_json({"type": "history", "messages": room["messages"]})
        await send_to_room(room, {"type": "presence", "count": len(room["connections"])})
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue
            message_type = str(data.get("type", "message"))
            if message_type == "message":
                username = str(data.get("username", "Guest")).strip()[:MAX_USERNAME_LENGTH] or "Guest"
                message = str(data.get("message", "")).strip()[:MAX_MESSAGE_LENGTH]
                if not message:
                    continue
                message_data = {
                    "type": "message",
                    "username": username,
                    "message": message,
                    "time": datetime.datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%I:%M %p"),
                }
                room["messages"].append(message_data)
                room["messages"] = room["messages"][-MAX_CHAT_MESSAGES:]
                await send_to_room(room, message_data)
            elif message_type == "signal":
                signal_data = data.get("data")
                if not isinstance(signal_data, dict):
                    continue
                signal_kind = str(signal_data.get("type", ""))
                if signal_kind not in {"offer", "answer", "candidate", "ice-candidate", "end"}:
                    continue
                await send_to_room(room, {"type": "signal", "data": signal_data}, exclude=websocket)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if websocket in room["connections"]:
            room["connections"].remove(websocket)
        await send_to_room(room, {"type": "signal", "data": {"type": "end"}})
        await send_to_room(room, {"type": "presence", "count": len(room["connections"])})


# --- PvP Multiplayer Arena ---
pvp_rooms: Dict[str, Dict[str, WebSocket]] = {}


@app.get("/pvp", response_class=HTMLResponse)
async def pvp_page():
    pvp_file = STATIC_DIR / "pvp.html"
    if not pvp_file.exists():
        raise HTTPException(status_code=404, detail="pvp.html not found")
    return FileResponse(str(pvp_file))


@app.websocket("/ws/pvp/{room_id}")
async def ws_pvp(websocket: WebSocket, room_id: str):
    await websocket.accept()
    room_key = room_id.strip().upper()
    room = pvp_rooms.setdefault(room_key, {})

    if room_key.startswith("1V1-") and len(room) >= 2:
        await websocket.send_json({
            "type": "room_full",
            "message": "1v1 room full hai (max 2 players).",
        })
        await websocket.close(code=1008, reason="1v1 room full")
        return

    client_id = None
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue

            msg_type = data.get("type")
            sender_id = data.get("id")

            if msg_type == "join" and sender_id:
                client_id = str(sender_id)
                room[client_id] = websocket
                continue

            if msg_type in ("state", "hit", "kill"):
                for pid, peer_ws in list(room.items()):
                    if pid != sender_id:
                        try:
                            await peer_ws.send_text(raw)
                        except Exception:
                            room.pop(pid, None)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        current_room = pvp_rooms.get(room_key)
        if current_room is not None:
            if client_id and current_room.get(client_id) is websocket:
                current_room.pop(client_id, None)
                for peer_ws in list(current_room.values()):
                    try:
                        await peer_ws.send_json({"type": "peer_left", "id": client_id})
                    except Exception:
                        pass
            if not current_room:
                pvp_rooms.pop(room_key, None)


@app.post("/api/plant-scan")
async def plant_scan(file: UploadFile = File(...)):
    contents = await file.read()
    if len(contents) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be under 8 MB")
    image_array = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="Invalid image")
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    yellow_mask = cv2.inRange(hsv, np.array([15, 40, 40]), np.array([40, 255, 255]))
    brown_mask = cv2.inRange(hsv, np.array([5, 40, 20]), np.array([20, 255, 180]))
    total_pixels = image.shape[0] * image.shape[1]
    yellow_percent = round(cv2.countNonZero(yellow_mask) / total_pixels * 100, 2)
    brown_percent = round(cv2.countNonZero(brown_mask) / total_pixels * 100, 2)
    report = (
        f"Yellow area detected: {yellow_percent}%. "
        f"Brown area detected: {brown_percent}%. "
        "These are visual observations, not a confirmed diagnosis."
    )
    annotated = image.copy()
    contours, _ = cv2.findContours(yellow_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(annotated, contours, -1, (0, 255, 255), 2)
    contours, _ = cv2.findContours(brown_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(annotated, contours, -1, (42, 42, 165), 2)
    success, encoded = cv2.imencode(".jpg", annotated)
    if not success:
        raise HTTPException(status_code=500, detail="Could not process image")
    return {
        "report": report,
        "yellow_percent": yellow_percent,
        "brown_percent": brown_percent,
        "image": base64.b64encode(encoded.tobytes()).decode("utf-8"),
    }


@app.get("/", response_class=HTMLResponse)
async def home():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("JARVESH index.html not found. Please add static/index.html.", status_code=404)
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


@app.post("/api/command")
async def command_api(data: Command):
    return {"reply": answer(data.command)}


@app.get("/api/health")
async def api_health():
    return {"status": "ok", "db_configured": bool((os.getenv("DATABASE_URL") or "").strip())}


@app.get("/health")
async def health():
    return {
        "status": "online",
        "app": "JARVESH",
        "ai_required": False,
        "plant_doctor": True,
        "chat_rooms": True,
        "chat_room_limit": MAX_ROOM_USERS,
    }
