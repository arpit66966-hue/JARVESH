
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

MAPS = {
    "city": {
        "name": "City",
        "length": 240,
        "checkpoints": [60, 120, 180]
    },
    "desert": {
        "name": "Desert",
        "length": 180,
        "checkpoints": [45, 90, 135]
    },
    "space": {
        "name": "Space",
        "length": 300,
        "checkpoints": [75, 150, 225]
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


def room_state(room):
    return {
        "type": "state",
        "code": room["code"],
        "status": room["status"],
        "host": room["host"],
        "mode": room["mode"],
        "difficulty": room["difficulty"],
        "map_id": room["map_id"],
        "duration": room["duration"],
        "players": list(room["players"].values()),
        "track": {
            "length": room["track"]["length"],
            "checkpoints": room["track"]["checkpoints"]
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


# ---------------- MAP API ----------------

@router.get("/api/parkour/maps")
async def get_maps():
    return {
        "maps": [
            {
                "id": map_id,
                "name": data["name"],
                "length": data["length"],
                "checkpoints": data["checkpoints"]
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
        raise HTTPException(400, "Duration must be between 1 minute and 10 hours")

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

                await broadcast(room)
                await send_notice(room, "Game started!")

            # -------- PLAYER PROGRESS --------

            elif message_type == "progress":

                if room["status"] != "running":
                    continue

                player = room["players"].get(player_id)

                if player is None or player["finished"]:
                    continue

                try:
                    distance = float(data.get("distance", 0))
                except (TypeError, ValueError):
                    continue

                distance = max(0, min(distance, 100000000))

                # Prevent progress from moving backwards.
                player["distance"] = max(
                    player["distance"],
                    distance
                )

                # -------- CHECKPOINT SCORE --------

                checkpoints = room["track"]["checkpoints"]

                for index, checkpoint in enumerate(checkpoints):

                    if player["distance"] >= checkpoint:
                        if player["checkpoint"] < index + 1:
                            player["checkpoint"] = index + 1
                            player["score"] = (index + 1) * 100

                await broadcast(room)

            # -------- PLAYER DEATH / RESPAWN --------

            elif message_type == "death":

                player = room["players"].get(player_id)

                if player is None:
                    continue

                checkpoint_score = player["checkpoint"] * 100

                player["distance"] = 0
                player["score"] = checkpoint_score
                player["finished"] = False

                # Other players are not modified.
                await broadcast(room)

            # -------- RESTART GAME --------

            elif message_type == "restart":

                if player_id != room["host"]:
                    continue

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

            # -------- PLAYER FINISHED --------

            elif message_type == "finish":

                player = room["players"].get(player_id)

                if player is None:
                    continue

                player["finished"] = True

                room["ranking"] = sorted(
                    room["players"].values(),
                    key=lambda p: p["distance"],
                    reverse=True
                )

                await broadcast(room)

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
