
import asyncio
import secrets
import string
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel

router = APIRouter()

# ---------------- CONFIGURATION ----------------

MAX_PLAYERS = 10
ROOMS = {}

CHECKPOINT_INTERVAL = 60
CHECKPOINT_POINTS = 100

# Bahut bada track length = endless track ke liye backend limit.
ENDLESS_LENGTH = 1_000_000_000

MAPS = {
    "city": {
        "name": "City",
        "length": ENDLESS_LENGTH,
        "checkpoints": [60, 120, 180]
    },
    "desert": {
        "name": "Desert",
        "length": ENDLESS_LENGTH,
        "checkpoints": [60, 120, 180]
    },
    "space": {
        "name": "Space",
        "length": ENDLESS_LENGTH,
        "checkpoints": [60, 120, 180]
    }
}


# ---------------- HELPERS ----------------

def create_code():
    chars = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(chars) for _ in range(6))


def make_player(name, player_id):
    return {
        "id": player_id,
        "name": name[:20] or "Player",
        "distance": 0,
        "score": 0,
        "checkpoint": 0,
        "connected": True,
        "finished": False
    }


def elapsed_time(room):
    if room["start_ms"] is None:
        return 0

    return max(0, int((time.time() * 1000 - room["start_ms"]) / 1000))


def room_state(room):
    elapsed = elapsed_time(room) if room["status"] != "waiting" else 0
    remaining = max(0, room["duration"] - elapsed)

    return {
        "type": "state",
        "code": room["code"],
        "status": room["status"],
        "host": room["host"],
        "mode": room["mode"],
        "difficulty": room["difficulty"],
        "map_id": room["map_id"],
        "duration": room["duration"],
        "elapsed_seconds": elapsed,
        "remaining_seconds": remaining,
        "players": list(room["players"].values()),
        "track": {
            "length": room["track"]["length"],
            "checkpoints": room["track"]["checkpoints"],
            "checkpoint_interval": CHECKPOINT_INTERVAL
        },
        "start_ms": room["start_ms"],
        "winner": room["winner"],
        "ranking": room["ranking"]
    }


async def broadcast(room):
    message = room_state(room)
    disconnected = []

    for player_id, websocket in list(room["connections"].items()):
        try:
            await websocket.send_json(message)
        except Exception:
            disconnected.append(player_id)

    for player_id in disconnected:
        room["connections"].pop(player_id, None)

        if player_id in room["players"]:
            room["players"][player_id]["connected"] = False


async def send_notice(room, message):
    for websocket in list(room["connections"].values()):
        try:
            await websocket.send_json({
                "type": "notice",
                "message": message
            })
        except Exception:
            pass


def update_ranking(room):
    room["ranking"] = sorted(
        room["players"].values(),
        key=lambda p: (p["score"], p["distance"]),
        reverse=True
    )


async def end_game_after_duration(room):
    try:
        await asyncio.sleep(room["duration"])

        if room["status"] != "running":
            return

        room["status"] = "ended"
        update_ranking(room)

        await broadcast(room)
        await send_notice(room, "Time over! Game ended.")

    except asyncio.CancelledError:
        pass


# ---------------- MAP API ----------------

@router.get("/api/parkour/maps")
async def get_maps():
    return {
        "maps": [
            {
                "id": map_id,
                "name": data["name"],
                "length": data["length"],
                "checkpoints": data["checkpoints"],
                "checkpoint_interval": CHECKPOINT_INTERVAL
            }
            for map_id, data in MAPS.items()
        ]
    }


# ---------------- ROOM CREATION ----------------

class CreateRoom(BaseModel):
    mode: str = "multi"
    difficulty: str = "normal"
    map_id: str = "city"
    duration: int = 300


@router.post("/api/parkour/create")
async def create_parkour_room(data: CreateRoom):

    if data.map_id not in MAPS:
        raise HTTPException(400, "Invalid map")

    if data.mode not in ["solo", "multi"]:
        raise HTTPException(400, "Invalid game mode")

    if not 60 <= data.duration <= 36000:
        raise HTTPException(
            400,
            "Duration must be between 1 minute and 10 hours"
        )

    if data.difficulty not in ["easy", "normal", "hard"]:
        raise HTTPException(400, "Invalid difficulty")

    code = create_code()

    while code in ROOMS:
        code = create_code()

    map_data = MAPS[data.map_id]

    ROOMS[code] = {
        "code": code,
        "mode": data.mode,
        "difficulty": data.difficulty,
        "map_id": data.map_id,
        "duration": data.duration,
        "status": "waiting",
        "host": None,
        "players": {},
        "connections": {},
        "track": {
            "length": map_data["length"],
            "checkpoints": map_data["checkpoints"]
        },
        "start_ms": None,
        "winner": None,
        "ranking": [],
        "timer_task": None,
        "lock": asyncio.Lock()
    }

    return {
        "success": True,
        "code": code
    }


# ---------------- WEBSOCKET GAME ----------------

@router.websocket("/ws/parkour/{code}")
async def parkour_websocket(
    websocket: WebSocket,
    code: str,
    name: str = "Player"
):

    room = ROOMS.get(code.upper())

    if room is None:
        await websocket.accept()
        await websocket.send_json({
            "type": "error",
            "message": "Room not found"
        })
        await websocket.close()
        return

    await websocket.accept()

    player_id = secrets.token_hex(8)

    async with room["lock"]:

        connected_count = len(room["connections"])

        if connected_count >= MAX_PLAYERS:
            await websocket.send_json({
                "type": "error",
                "message": "Room is full"
            })
            await websocket.close()
            return

        if room["status"] != "waiting":
            await websocket.send_json({
                "type": "error",
                "message": "Game has already started"
            })
            await websocket.close()
            return

        room["players"][player_id] = make_player(name, player_id)
        room["connections"][player_id] = websocket

        if room["host"] is None:
            room["host"] = player_id

    await websocket.send_json({
        "type": "joined",
        "player_id": player_id,
        "code": code,
        "host": room["host"] == player_id
    })

    await broadcast(room)

    try:
        while True:

            data = await websocket.receive_json()

            if not isinstance(data, dict):
                continue

            message_type = str(data.get("type", ""))

            # -------- START GAME --------

            if message_type == "start":

                if player_id != room["host"]:
                    continue

                if room["status"] != "waiting":
                    continue

                room["status"] = "running"
                room["start_ms"] = int(time.time() * 1000)
                room["winner"] = None
                room["ranking"] = []

                for player in room["players"].values():
                    player["distance"] = 0
                    player["score"] = 0
                    player["checkpoint"] = 0
                    player["finished"] = False

                room["timer_task"] = asyncio.create_task(
                    end_game_after_duration(room)
                )

                await broadcast(room)
                await send_notice(room, "Game started!")

            # -------- PLAYER PROGRESS --------

            elif message_type == "progress":

                if room["status"] != "running":
                    continue

                player = room["players"].get(player_id)

                if player is None:
                    continue

                try:
                    distance = float(data.get("distance", 0))
                except (TypeError, ValueError):
                    continue

                if distance < 0:
                    continue

                # Distance current run ki hai.
                # Death ke baad ye dobara zero se start hogi.
                player["distance"] = max(
                    player["distance"],
                    min(distance, ENDLESS_LENGTH)
                )

                # Har 60 distance par next checkpoint.
                # Respawn ke baad purana checkpoint score safe rahega.
                while player["distance"] >= (
                    (player["checkpoint"] + 1) * CHECKPOINT_INTERVAL
                ):
                    player["checkpoint"] += 1
                    player["score"] = (
                        player["checkpoint"] * CHECKPOINT_POINTS
                    )

                update_ranking(room)
                await broadcast(room)

            # -------- PLAYER DEATH / RESPAWN --------

            elif message_type == "death":

                if room["status"] != "running":
                    continue

                player = room["players"].get(player_id)

                if player is None:
                    continue

                # Sirf isi player ka distance reset hoga.
                player["distance"] = 0

                # Checkpoint aur score reset NAHI honge.
                player["score"] = (
                    player["checkpoint"] * CHECKPOINT_POINTS
                )

                player["finished"] = False

                # Baaki players ka data bilkul change nahi hoga.
                update_ranking(room)
                await broadcast(room)

            # -------- RESTART GAME --------

            elif message_type == "restart":

                if player_id != room["host"]:
                    continue

                if room["timer_task"]:
                    room["timer_task"].cancel()
                    room["timer_task"] = None

                room["status"] = "waiting"
                room["start_ms"] = None
                room["winner"] = None
                room["ranking"] = []

                for player in room["players"].values():
                    player["distance"] = 0
                    player["score"] = 0
                    player["checkpoint"] = 0
                    player["finished"] = False

                await broadcast(room)
                await send_notice(room, "Game restarted!")

            # -------- FINISH DISABLED --------

            elif message_type == "finish":
                # Endless mode mein finish line nahi hai.
                continue

    except WebSocketDisconnect:
        pass

    except Exception:
        pass

    finally:

        async with room["lock"]:

            room["connections"].pop(player_id, None)

            if player_id in room["players"]:
                room["players"][player_id]["connected"] = False

            if room["host"] == player_id:
                connected = list(room["connections"].keys())
                room["host"] = connected[0] if connected else None

        await broadcast(room)
