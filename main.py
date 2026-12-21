import re
import time
import base64
import secrets
import asyncio
import urllib.parse
from datetime import datetime

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, UploadFile, File, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

# ============================================================
# JARVESH BACKEND
# - Assistant command API
# - Plant Doctor image scan API
# - Two-person chat rooms with WebSocket signaling for WebRTC
# No login, no database.
# ============================================================

app = FastAPI(title="JARVESH AI", version="3.0")

MAX_MESSAGE_LENGTH = 1000
MAX_UPLOAD_BYTES = 8 * 1024 * 1024


class CommandRequest(BaseModel):
    command: str = Field(default="", max_length=2000)


# ---------------- BASIC ----------------

@app.get("/")
async def root():
    return {
        "name": "JARVESH AI",
        "status": "online",
        "message": "JARVESH backend is running.",
        "api": ["/api/command", "/api/plant-scan", "/api/room/create"],
    }


@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat() + "Z"}


# ---------------- COMMANDS ----------------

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
        reply = "OPEN_URL:https://www.google.com/search?q=" + urllib.parse.quote(query)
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

    height, width = image.shape[:2]
    scale = min(1.0, 1200 / max(height, width))
    if scale < 1:
        image = cv2.resize(image, (int(width * scale), int(height * scale)))
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

    yellow_mask = cv2.inRange(hsv, np.array([15, 45, 55]), np.array([38, 255, 255]))
    brown_mask = cv2.inRange(hsv, np.array([5, 35, 20]), np.array([25, 255, 170]))

    kernel = np.ones((5, 5), np.uint8)
    yellow_mask = cv2.morphologyEx(yellow_mask, cv2.MORPH_OPEN, kernel)
    brown_mask = cv2.morphologyEx(brown_mask, cv2.MORPH_OPEN, kernel)

    total_pixels = image.shape[0] * image.shape[1]
    yellow_percent = round(cv2.countNonZero(yellow_mask) / total_pixels * 100, 2)
    brown_percent = round(cv2.countNonZero(brown_mask) / total_pixels * 100, 2)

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


# ---------------- CHAT ROOMS + WEBSOCKET ----------------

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


# ---------------- STARTUP ----------------

@app.on_event("startup")
async def startup_message():
    print("JARVESH backend started.")
    print("API ready: /api/command, /api/plant-scan, /api/room")
