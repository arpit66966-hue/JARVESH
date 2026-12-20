
import datetime
import secrets
import string
import json
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import cv2
import numpy as np

from fastapi import FastAPI, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel


app = FastAPI(title="JARVESH")

app.mount("/static", StaticFiles(directory="static"), name="static")


class Command(BaseModel):
    command: str


# ---------------- LANGUAGE DETECTION ----------------

def detect_language(text):
    if any("\u0900" <= c <= "\u097F" for c in text):
        return "hi"

    hinglish_words = [
        "hai", "kya", "kaise", "mera", "tum", "batao",
        "kar", "chahiye", "nahi", "haan"
    ]

    words = text.lower().split()

    if any(word in hinglish_words for word in words):
        return "hinglish"

    return "en"


# ---------------- JARVESH AI ANSWER ----------------

def answer(raw):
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

    if "creator" in text or "who created you" in text:
        return "I was created by Arpit Shukla."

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

# Rooms are stored in memory.
# They are cleared if the server restarts.

rooms = {}


def create_room_id():
    characters = string.ascii_letters + string.digits
    return "".join(secrets.choice(characters) for _ in range(12))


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
    if room_id not in rooms:
        raise HTTPException(status_code=404, detail="Room not found")

    return {
        "success": True,
        "room_id": room_id,
        "messages": rooms[room_id]["messages"]
    }


@app.websocket("/ws/room/{room_id}")
async def room_websocket(websocket: WebSocket, room_id: str):
    if room_id not in rooms:
        await websocket.close(code=1008)
        return

    await websocket.accept()

    room = rooms[room_id]
    room["connections"].append(websocket)

    try:
        # Send previous messages to the joining user
        await websocket.send_json({
            "type": "history",
            "messages": room["messages"]
        })

        while True:
            data = await websocket.receive_json()

            message_type = data.get("type", "message")

            if message_type == "message":
                username = str(data.get("username", "Guest"))[:30]
                message = str(data.get("message", ""))[:1000]

                if not message.strip():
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

                # Keep only the latest 100 messages
                room["messages"] = room["messages"][-100:]

                for connection in list(room["connections"]):
                    try:
                        await connection.send_json(message_data)
                    except Exception:
                        pass

            elif message_type == "signal":
                # WebRTC signaling for future voice/video integration
                signal_data = {
                    "type": "signal",
                    "data": data.get("data")
                }

                for connection in list(room["connections"]):
                    if connection != websocket:
                        try:
                            await connection.send_json(signal_data)
                        except Exception:
                            pass

    except WebSocketDisconnect:
        pass

    except Exception:
        pass

    finally:
        if websocket in room["connections"]:
            room["connections"].remove(websocket)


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

    yellow_percent = round(
        yellow_pixels / total_pixels * 100, 2
    )

    brown_percent = round(
        brown_pixels / total_pixels * 100, 2
    )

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

    cv2.drawContours(
        annotated,
        contours,
        -1,
        (0, 255, 255),
        2
    )

    contours, _ = cv2.findContours(
        brown_mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    cv2.drawContours(
        annotated,
        contours,
        -1,
        (42, 42, 165),
        2
    )

    success, encoded = cv2.imencode(".jpg", annotated)

    if not success:
        raise HTTPException(
            status_code=500,
            detail="Could not process image"
        )

    import base64

    image_base64 = base64.b64encode(
        encoded.tobytes()
    ).decode("utf-8")

    return {
        "report": report,
        "yellow_percent": yellow_percent,
        "brown_percent": brown_percent,
        "image": image_base64
    }


# ---------------- HOME PAGE ----------------

@app.get("/", response_class=HTMLResponse)
async def home():
    index_file = Path("static/index.html")

    if not index_file.exists():
        return HTMLResponse("JARVESH index.html not found")

    return HTMLResponse(
        index_file.read_text(encoding="utf-8")
    )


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
        "chat_rooms": True
    }
