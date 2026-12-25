import base64
import datetime
import secrets
import string
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np

from fastapi import FastAPI, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from games import router as games_router
from parkour import router as parkour_router
from chat_module import init_db, router as chat_router


# ---------------- APP SETUP ----------------

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
    except Exception as exc:
        print(f"DB init warning: {exc}")
    yield


app = FastAPI(title="JARVESH", lifespan=lifespan)

app.include_router(games_router)
app.include_router(parkour_router)
app.include_router(chat_router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class Command(BaseModel):
    command: str


# ---------------- LANGUAGE DETECTION ----------------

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
        return (
            "I was created by Arpit Shukla. "
            "My helper is Vinayak Mishra."
        )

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
        return (
            "Parkour Rush (Endless mode, Solo & Multiplayer, 1 min to 10 hr): "
            "open /parkour"
        )

    if "pvp" in text:
        return "JARVESH PvP (Solo Bot, Public Arena & 1v1 Duel, Mobile + PC): open /pvp"

    if "games" in text or "game" in text:
        return (
            "Available games: Tic Tac Toe, Connect Four, Rock Paper Scissors, "
            "Chess, Hangman, Number Guess, Parkour Rush, JARVESH PvP. "
            "Open them here: /games (Solo ya Multiplayer dono available hain)."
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


# ---------------- PVP ARENA & MULTIPLAYER ----------------

MAX_1V1_PLAYERS = 2
pvp_rooms: dict[str, dict[str, WebSocket]] = defaultdict(dict)


def is_1v1_room(room_id: str) -> bool:
    code = room_id.strip().upper()
    return code.startswith("1V1-") or code.startswith("DUEL-")


@app.get("/pvp")
async def pvp_page():
    pvp_file = STATIC_DIR / "pvp.html"
    if not pvp_file.exists():
        return HTMLResponse("static/pvp.html not found", status_code=404)
    return FileResponse(str(pvp_file))


@app.websocket("/ws/pvp/{room_id}")
async def pvp_websocket(websocket: WebSocket, room_id: str):
    code = room_id.strip().upper()
    await websocket.accept()

    room = pvp_rooms[code]
    if is_1v1_room(code) and len(room) >= MAX_1V1_PLAYERS:
        await websocket.send_json({
            "type": "room_full",
            "message": "1v1 Duel arena full hai (sirf 2 players allowed)."
        })
        await websocket.close(code=1008, reason="1v1 room full")
        return

    client_id = f"ws_{id(websocket)}"
    room[client_id] = websocket

    try:
        while True:
            text = await websocket.receive_text()
            dead = []
            for peer_id, peer in list(room.items()):
                if peer_id == client_id:
                    continue
                try:
                    await peer.send_text(text)
                except Exception:
                    dead.append(peer_id)
            for peer_id in dead:
                room.pop(peer_id, None)
    except WebSocketDisconnect:
        pass
    finally:
        room.pop(client_id, None)
        if not room:
            pvp_rooms.pop(code, None)


# ---------------- CHAT ROOM SYSTEM ----------------
# Rooms are stored in server memory. They are cleared after a server restart.
# Each room supports up to TWO connected users for one-to-one WebRTC calls.

rooms = {}
MAX_ROOM_USERS = 2
MAX_CHAT_MESSAGES = 100
MAX_USERNAME_LENGTH = 30
MAX_MESSAGE_LENGTH = 1000


def create_room_id() -> str:
    characters = string.ascii_letters + string.digits
    return "".join(secrets.choice(characters) for _ in range(12))


async def send_to_room(room: dict, payload: dict, exclude: WebSocket = None):
    """Send one event to connected room members, optionally excluding sender."""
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
        "connections": []
    }

    return {
        "success": True,
        "room_id": room_id,
        "room_link": f"/?room={room_id}"
    }


@app.get("/api/room/{room_id}")
async def get_room(room_id: str):
    room = rooms.get(room_id)

    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")

    return {
        "success": True,
        "room_id": room_id,
        "messages": room["messages"]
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
            "message": "This room already has two connected users."
        })
        await websocket.close(code=1008, reason="Room is full")
        return

    room["connections"].append(websocket)

    try:
        await websocket.send_json({
            "type": "history",
            "messages": room["messages"]
        })

        await send_to_room(room, {
            "type": "presence",
            "count": len(room["connections"])
        })

        while True:
            data = await websocket.receive_json()

            if not isinstance(data, dict):
                continue

            message_type = str(data.get("type", "message"))

            if message_type == "message":
                username = str(data.get("username", "Guest")).strip()
                message = str(data.get("message", "")).strip()

                username = username[:MAX_USERNAME_LENGTH] or "Guest"
                message = message[:MAX_MESSAGE_LENGTH]

                if not message:
                    continue

                message_data = {
                    "type": "message",
                    "username": username,
                    "message": message,
                    "time": datetime.datetime.now(
                        ZoneInfo("Asia/Kolkata")
                    ).strftime("%I:%M %p")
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
                    "end"
                }

                if signal_kind not in allowed_signal_types:
                    continue

                await send_to_room(room, {
                    "type": "signal",
                    "data": signal_data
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
            "data": {"type": "end"}
        })

        await send_to_room(room, {
            "type": "presence",
            "count": len(room["connections"])
        })


# ---------------- PLANT DOCTOR ----------------

@app.post("/api/plant-scan")
async def plant_scan(file: UploadFile = File(...)):
    contents = await file.read()

    if len(contents) > 8 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="Image must be under 8 MB"
        )

    image_array = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

    if image is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid image"
        )

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

    yellow_mask = cv2.inRange(
        hsv,
        np.array([15, 40, 40]),
        np.array([40, 255, 255])
    )

    brown_mask = cv2.inRange(
        hsv,
        np.array([5, 40, 20]),
        np.array([20, 255, 180])
    )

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

    contours, _ = cv2.findContours(
        yellow_mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )
    cv2.drawContours(annotated, contours, -1, (0, 255, 255), 2)

    contours, _ = cv2.findContours(
        brown_mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )
    cv2.drawContours(annotated, contours, -1, (42, 42, 165), 2)

    success, encoded = cv2.imencode(".jpg", annotated)

    if not success:
        raise HTTPException(
            status_code=500,
            detail="Could not process image"
        )

    image_base64 = base64.b64encode(encoded.tobytes()).decode("utf-8")

    return {
        "report": report,
        "yellow_percent": yellow_percent,
        "brown_percent": brown_percent,
        "image": image_base64
    }


# ---------------- SOCIAL PAGE ----------------

@app.get("/social", response_class=HTMLResponse)
async def social_page():
    social_file = STATIC_DIR / "social.html"
    if not social_file.exists():
        return HTMLResponse("static/social.html not found", status_code=404)
    return FileResponse(str(social_file))


# ---------------- HOME PAGE ----------------

@app.get("/", response_class=HTMLResponse)
async def home():
    index_file = STATIC_DIR / "index.html"

    if not index_file.exists():
        return HTMLResponse(
            "JARVESH index.html not found. Please add static/index.html.",
            status_code=404
        )

    return HTMLResponse(index_file.read_text(encoding="utf-8"))


# ---------------- COMMAND API ----------------

@app.post("/api/command")
async def command_api(data: Command):
    return {
        "reply": answer(data.command)
    }


# ---------------- HEALTH CHECK ----------------

@app.get("/health")
async def health():
    return {
        "status": "online",
        "app": "JARVESH",
        "ai_required": False,
        "plant_doctor": True,
        "chat_rooms": True,
        "chat_room_limit": MAX_ROOM_USERS
    }
