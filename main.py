import base64
import datetime
import json
import secrets
import string
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    Query,
)
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from games import router as games_router
from parkour import router as parkour_router
from chat_module import router as chat_router, init_db


# ---------------- APP SETUP ----------------

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DM_STORAGE_FILE = BASE_DIR / "dms.json"

app = FastAPI(title="JARVESH")

app.include_router(games_router)
app.include_router(parkour_router)
app.include_router(chat_router)

# Database tables (users, sessions, posts, messages) ko app start par banayein.
try:
    init_db()
    print("init_db OK")
except Exception as e:
    print("init_db failed:", repr(e))

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class Command(BaseModel):
    command: str


class DMRequest(BaseModel):
    sender: str
    receiver: str
    message: str


MAX_ROOM_USERS = 2
MAX_CHAT_MESSAGES = 100
MAX_DM_MESSAGES = 500
MAX_USERNAME_LENGTH = 30
MAX_MESSAGE_LENGTH = 1000


# ---------------- DM STORAGE & REAL-TIME ----------------

dm_connections: dict[str, list[WebSocket]] = {}


def _ist_time() -> str:
    return datetime.datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%I:%M %p")


def _dm_pair_key(user_a: str, user_b: str) -> str:
    pair = sorted([user_a.strip().lower(), user_b.strip().lower()])
    return f"{pair[0]}__{pair[1]}"


def _load_dms() -> list[dict]:
    if not DM_STORAGE_FILE.exists():
        return []
    try:
        data = json.loads(DM_STORAGE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_dms(items: list[dict]) -> None:
    DM_STORAGE_FILE.write_text(
        json.dumps(items[-MAX_DM_MESSAGES:], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _append_dm(sender: str, receiver: str, message: str) -> dict:
    entry = {
        "type": "dm",
        "from": sender,
        "to": receiver,
        "message": message,
        "time": _ist_time(),
    }
    items = _load_dms()
    items.append(entry)
    _save_dms(items)
    return entry


async def _broadcast_dm(key: str, payload: dict, exclude: WebSocket | None = None):
    dead = []
    for ws in list(dm_connections.get(key, [])):
        if ws is exclude:
            continue
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in dm_connections.get(key, []):
            dm_connections[key].remove(ws)


@app.post("/api/dm/send")
async def dm_send(payload: DMRequest):
    sender = payload.sender.strip()[:MAX_USERNAME_LENGTH]
    receiver = payload.receiver.strip()[:MAX_USERNAME_LENGTH]
    message = payload.message.strip()[:MAX_MESSAGE_LENGTH]

    if not sender or not receiver or not message:
        raise HTTPException(
            status_code=400,
            detail="sender, receiver, and message are required",
        )

    entry = _append_dm(sender, receiver, message)
    key = _dm_pair_key(sender, receiver)
    await _broadcast_dm(key, entry)

    return {"success": True, "message": entry}


@app.get("/api/dm/history")
async def dm_history(
    user1: str = Query(..., min_length=1),
    user2: str = Query(..., min_length=1),
    limit: int = Query(100, ge=1, le=300),
):
    u1 = user1.strip().lower()
    u2 = user2.strip().lower()

    items = _load_dms()
    thread = [
        m for m in items
        if (str(m.get("from", "")).strip().lower() == u1 and str(m.get("to", "")).strip().lower() == u2)
        or (str(m.get("from", "")).strip().lower() == u2 and str(m.get("to", "")).strip().lower() == u1)
    ]

    return {
        "success": True,
        "messages": thread[-limit:],
    }


@app.websocket("/ws/dm/{user1}/{user2}")
async def dm_websocket(websocket: WebSocket, user1: str, user2: str):
    key = _dm_pair_key(user1, user2)
    await websocket.accept()
    dm_connections.setdefault(key, []).append(websocket)

    try:
        items = _load_dms()
        u1 = user1.strip().lower()
        u2 = user2.strip().lower()
        history = [
            m for m in items
            if (str(m.get("from", "")).strip().lower() == u1 and str(m.get("to", "")).strip().lower() == u2)
            or (str(m.get("from", "")).strip().lower() == u2 and str(m.get("to", "")).strip().lower() == u1)
        ][-100:]
        await websocket.send_json({"type": "history", "messages": history})

        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue

            sender = str(data.get("from", user1)).strip()[:MAX_USERNAME_LENGTH]
            receiver = str(data.get("to", user2)).strip()[:MAX_USERNAME_LENGTH]
            message = str(data.get("message", "")).strip()[:MAX_MESSAGE_LENGTH]

            if not sender or not receiver or not message:
                continue

            entry = _append_dm(sender, receiver, message)
            await _broadcast_dm(key, entry)

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if websocket in dm_connections.get(key, []):
            dm_connections[key].remove(websocket)


# ---------------- LANGUAGE DETECTION ----------------

def detect_language(text: str) -> str:
    if any("\u0900" <= char <= "\u097F" for char in text):
        return "hi"

    hinglish_words = {
        "hai", "kya", "kaise", "mera", "tum", "batao",
        "kar", "chahiye", "nahi", "haan",
    }

    words = text.lower().split()

    if any(word in hinglish_words for word in words):
        return "hinglish"

    return "en"


# ---------------- JARVESH AI ANSWER ----------------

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
        return "Current time is " + _ist_time()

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
        return (
            "Parkour Rush (Endless mode, Solo & Multiplayer, 1 min to 10 hr): "
            "open /parkour"
        )

    if "games" in text or "game" in text:
        return (
            "Available games: Tic Tac Toe, Connect Four, Rock Paper Scissors, "
            "Chess, Hangman, Number Guess, Parkour Rush. Open them here: /games "
            "(Solo ya Multiplayer dono available hain)."
        )

    if "help" in text:
        return (
            "I can tell time and date, open websites, answer basic "
            "questions, scan plants and help with chat rooms."
        )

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


# ---------------- CHAT ROOM SYSTEM ----------------

rooms = {}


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

    rooms[room_id] = {
        "messages": [],
        "connections": [],
    }

    return {
        "success": True,
        "room_id": room_id,
        "room_link": f"/?room={room_id}",
    }


@app.get("/api/room/{room_id}")
async def get_room(room_id: str):
    room = rooms.get(room_id)

    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")

    return {
        "success": True,
        "room_id": room_id,
        "messages": room["messages"],
    }


@app.websocket("/ws/room/{room_id}")
async def room_websocket(websocket: WebSocket, room_id: str):
    room = rooms.get(room_id)

    if room is None:
        await websocket.close(code=1008, reason="Room not found")
        return

    await websocket.accept()

    if len(room["connections"]) >= MAX_ROOM_USERS:
        await websocket.send_json({
            "type": "room_full",
            "message": "This room already has two connected users.",
        })
        await websocket.close(code=1008, reason="Room is full")
        return

    room["connections"].append(websocket)

    try:
        await websocket.send_json({
            "type": "history",
            "messages": room["messages"],
        })

        await send_to_room(room, {
            "type": "presence",
            "count": len(room["connections"]),
        })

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
                    "time": _ist_time(),
                }

                room["messages"].append(message_data)
                room["messages"] = room["messages"][-MAX_CHAT_MESSAGES:]

                await send_to_room(room, message_data)

            elif message_type == "signal":
                signal_data = data.get("data")
                if not isinstance(signal_data, dict):
                    continue

                signal_kind = str(signal_data.get("type", ""))
                allowed_signal_types = {
                    "offer",
                    "answer",
                    "candidate",
                    "ice-candidate",
                    "end",
                }
                if signal_kind not in allowed_signal_types:
                    continue

                await send_to_room(room, {
                    "type": "signal",
                    "data": signal_data,
                }, exclude=websocket)

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if websocket in room["connections"]:
            room["connections"].remove(websocket)

        await send_to_room(room, {
            "type": "signal",
            "data": {"type": "end"},
        })

        await send_to_room(room, {
            "type": "presence",
            "count": len(room["connections"]),
        })


# ---------------- PLANT DOCTOR ----------------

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

    yellow_pixels = cv2.countNonZero(yellow_mask)
    brown_pixels = cv2.countNonZero(brown_mask)
    total_pixels = image.shape[0] * image.shape[1]

    yellow_percent = round(yellow_pixels / total_pixels * 100, 2)
    brown_percent = round(brown_pixels / total_pixels * 100, 2)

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

    image_base64 = base64.b64encode(encoded.tobytes()).decode("utf-8")

    return {
        "report": report,
        "yellow_percent": yellow_percent,
        "brown_percent": brown_percent,
        "image": image_base64,
    }


# ---------------- HOME PAGE ----------------

@app.get("/", response_class=HTMLResponse)
async def home():
    index_file = STATIC_DIR / "index.html"

    if not index_file.exists():
        return HTMLResponse(
            "JARVESH index.html not found. Please add static/index.html.",
            status_code=404,
        )

    return HTMLResponse(index_file.read_text(encoding="utf-8"))


# ---------------- COMMAND API ----------------

@app.post("/api/command")
async def command_api(data: Command):
    return {"reply": answer(data.command)}


# ---------------- HEALTH CHECK ----------------

@app.get("/health")
async def health():
    return {
        "status": "online",
        "app": "JARVESH",
        "ai_required": False,
        "plant_doctor": True,
        "chat_rooms": True,
        "dm_enabled": True,
        "chat_room_limit": MAX_ROOM_USERS,
    }
