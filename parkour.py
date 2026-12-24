import asyncio
import secrets
import string
import time
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

router = APIRouter()

BASE_DIR = Path(__file__).resolve().parent

# ---------------- CONFIGURATION ----------------

MAX_PLAYERS = 10
MIN_DURATION = 60          # 1 minute
MAX_DURATION = 36000       # 10 hours
CHECKPOINT_STEP = 100      # Every 100 points

ROOMS: Dict[str, dict] = {}

MAPS = {
    "city": {
        "name": "City",
        "length": None,
        "checkpoints": [100, 200, 300],
        "endless": True,
    },
    "desert": {
        "name": "Desert",
        "length": None,
        "checkpoints": [100, 200, 300],
        "endless": True,
    },
    "space": {
        "name": "Space",
        "length": None,
        "checkpoints": [100, 200, 300],
        "endless": True,
    },
}


# ---------------- HELPERS ----------------

def create_code() -> str:
    chars = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(chars) for _ in range(6))


def compute_checkpoints_for_score(score: int, min_visible: int = 300) -> List[int]:
    highest_unlocked = (max(0, score) // CHECKPOINT_STEP) * CHECKPOINT_STEP
    top = max(min_visible, highest_unlocked + CHECKPOINT_STEP)
    return list(range(CHECKPOINT_STEP, top + 1, CHECKPOINT_STEP))


def make_player(name: str, player_id: str) -> dict:
    return {
        "id": player_id,
        "name": (name or "Player")[:20],
        "distance": 0.0,
        "score": 0,
        "checkpoint": 0,
        "checkpoint_score": 0,
        "deaths": 0,
        "alive": True,
        "connected": True,
        "finished": False,
    }


def get_remaining_seconds(room: dict, now_ms: Optional[int] = None) -> int:
    duration = int(room.get("duration", 300))
    start_ms = room.get("start_ms")
    if room.get("status") != "running" or not start_ms:
        return duration
    now = now_ms if now_ms is not None else int(time.time() * 1000)
    elapsed_sec = max(0.0, (now - start_ms) / 1000.0)
    return max(0, int(duration - elapsed_sec))


def room_state(room: dict) -> dict:
    now_ms = int(time.time() * 1000)
    remaining = get_remaining_seconds(room, now_ms)
    max_player_score = max(
        (p.get("score", 0) for p in room["players"].values()),
        default=0,
    )
    dynamic_checkpoints = compute_checkpoints_for_score(max_player_score)

    return {
        "type": "state",
        "code": room["code"],
        "status": room["status"],
        "host": room["host"],
        "mode": room["mode"],
        "difficulty": room["difficulty"],
        "map_id": room["map_id"],
        "endless": True,
        "has_finish_line": False,
        "checkpoint_step": CHECKPOINT_STEP,
        "duration": room["duration"],
        "remaining_seconds": remaining,
        "players": list(room["players"].values()),
        "track": {
            "length": None,
            "endless": True,
            "checkpoints": dynamic_checkpoints,
        },
        "start_ms": room["start_ms"],
        "winner": room["winner"],
        "ranking": room["ranking"],
    }


async def broadcast(room: dict) -> None:
    message = room_state(room)
    disconnected = []

    for player_id, websocket in list(room["connections"].items()):
        try:
            await websocket.send_json(message)
        except Exception:
            disconnected.append(player_id)

    if disconnected:
        async with room["lock"]:
            for player_id in disconnected:
                room["connections"].pop(player_id, None)
                if player_id in room["players"]:
                    room["players"][player_id]["connected"] = False
            if room["host"] in disconnected:
                connected = list(room["connections"].keys())
                room["host"] = connected[0] if connected else None


async def send_notice(room: dict, message: str) -> None:
    for websocket in list(room["connections"].values()):
        try:
            await websocket.send_json({
                "type": "notice",
                "message": message,
            })
        except Exception:
            pass


async def watch_room_timer(code: str, start_ms: int, duration: int) -> None:
    try:
        await asyncio.sleep(duration)
        room = ROOMS.get(code)
        if not room:
            return
        async with room["lock"]:
            if room.get("status") == "running" and room.get("start_ms") == start_ms:
                room["status"] = "finished"
                room["ranking"] = sorted(
                    room["players"].values(),
                    key=lambda p: (p["score"], p["distance"], -p["deaths"]),
                    reverse=True,
                )
                room["winner"] = room["ranking"][0]["id"] if room["ranking"] else None
        await broadcast(room)
        await send_notice(room, "Time is up! Endless run completed.")
    except asyncio.CancelledError:
        pass


def cancel_timer_task(room: dict) -> None:
    task = room.get("timer_task")
    if task and not task.done():
        task.cancel()
    room["timer_task"] = None


# ---------------- PAGE ROUTE ----------------

@router.get("/parkour", response_class=HTMLResponse)
async def parkour_page():
    candidates = [
        BASE_DIR / "static" / "parkour-rush.html",
        BASE_DIR / "static" / "parkour.html",
        BASE_DIR / "templates" / "parkour-rush.html",
        BASE_DIR / "templates" / "parkour.html",
        BASE_DIR / "parkour-rush.html",
        BASE_DIR / "parkour.html",
    ]
    for path in candidates:
        if path.exists():
            return HTMLResponse(path.read_text(encoding="utf-8"))
    return HTMLResponse("Parkour Rush HTML file not found.", status_code=404)


# ---------------- MAP API ----------------

@router.get("/api/parkour/maps")
async def get_maps():
    return {
        "maps": [
            {
                "id": map_id,
                "name": data["name"],
                "length": data["length"],
                "endless": True,
                "checkpoint_step": CHECKPOINT_STEP,
                "checkpoints": data["checkpoints"],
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

    if not MIN_DURATION <= data.duration <= MAX_DURATION:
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
        "duration": int(data.duration),
        "status": "waiting",
        "host": None,
        "players": {},
        "connections": {},
        "track": {
            "length": map_data["length"],
            "endless": True,
            "checkpoints": list(map_data["checkpoints"]),
        },
        "start_ms": None,
        "winner": None,
        "ranking": [],
        "timer_task": None,
        "lock": asyncio.Lock(),
    }

    return {
        "success": True,
        "code": code,
        "endless": True,
        "checkpoint_step": CHECKPOINT_STEP,
        "duration": int(data.duration),
    }


# ---------------- WEBSOCKET GAME ----------------

@router.websocket("/ws/parkour/{code}")
async def parkour_websocket(
    websocket: WebSocket,
    code: str,
    name: str = "Player",
):
    room_code = code.upper()
    room = ROOMS.get(room_code)

    if room is None:
        await websocket.accept()
        await websocket.send_json({
            "type": "error",
            "message": "Room not found",
        })
        await websocket.close()
        return

    await websocket.accept()
    player_id = secrets.token_hex(8)

    async with room["lock"]:
        connected_count = len(room["connections"])
        max_allowed = 1 if room["mode"] == "solo" else MAX_PLAYERS

        if connected_count >= max_allowed:
            await websocket.send_json({
                "type": "error",
                "message": "Room is full",
            })
            await websocket.close()
            return

        if room["status"] == "finished":
            await websocket.send_json({
                "type": "error",
                "message": "Game has already finished",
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
        "code": room_code,
        "host": room["host"] == player_id,
        "endless": True,
        "checkpoint_step": CHECKPOINT_STEP,
    })

    await broadcast(room)

    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue

            message_type = str(data.get("type", ""))

            if message_type == "start":
                async with room["lock"]:
                    if player_id != room["host"]:
                        continue
                    if room["status"] == "running":
                        continue

                    cancel_timer_task(room)
                    start_ms = int(time.time() * 1000)
                    room["status"] = "running"
                    room["start_ms"] = start_ms
                    room["winner"] = None
                    room["ranking"] = []

                    for p in room["players"].values():
                        p["distance"] = 0.0
                        p["score"] = 0
                        p["checkpoint"] = 0
                        p["checkpoint_score"] = 0
                        p["deaths"] = 0
                        p["alive"] = True
                        p["finished"] = False

                    room["timer_task"] = asyncio.create_task(
                        watch_room_timer(room_code, start_ms, room["duration"])
                    )

                await broadcast(room)
                await send_notice(room, "Endless Parkour Rush started!")

            elif message_type == "progress":
                async with room["lock"]:
                    if room["status"] != "running":
                        continue

                    player = room["players"].get(player_id)
                    if player is None:
                        continue

                    try:
                        distance = float(data.get("distance", player["distance"]))
                    except (TypeError, ValueError):
                        continue

                    distance = max(0.0, min(distance, 100000000.0))

                    raw_score = data.get("score")
                    if raw_score is not None:
                        try:
                            client_score = max(0, int(raw_score))
                        except (TypeError, ValueError):
                            client_score = player["score"]
                    else:
                        client_score = player["score"]

                    player["distance"] = max(player["distance"], distance)
                    player["score"] = max(player["score"], client_score, int(player["distance"]))

                    cp_index = player["score"] // CHECKPOINT_STEP
                    if cp_index > player["checkpoint"]:
                        player["checkpoint"] = cp_index
                        player["checkpoint_score"] = cp_index * CHECKPOINT_STEP

                    player["alive"] = True
                    player["finished"] = False

                await broadcast(room)

            elif message_type == "death":
                async with room["lock"]:
                    player = room["players"].get(player_id)
                    if player is None:
                        continue

                    cp = int(player.get("checkpoint", 0))
                    checkpoint_score = cp * CHECKPOINT_STEP
                    respawn_distance = float(cp * 100)

                    player["checkpoint_score"] = checkpoint_score
                    player["distance"] = max(float(player.get("distance", 0.0)), respawn_distance)
                    player["score"] = checkpoint_score
                    player["deaths"] += 1
                    player["alive"] = True
                    player["finished"] = False

                await broadcast(room)
                await websocket.send_json({
                    "type": "respawned",
                    "player_id": player_id,
                    "distance": respawn_distance,
                    "score": checkpoint_score,
                    "checkpoint": cp,
                    "remaining_seconds": get_remaining_seconds(room),
                })

            elif message_type == "restart":
                async with room["lock"]:
                    if player_id != room["host"]:
                        continue

                    cancel_timer_task(room)
                    room["status"] = "waiting"
                    room["start_ms"] = None
                    room["winner"] = None
                    room["ranking"] = []

                    for p in room["players"].values():
                        p["distance"] = 0.0
                        p["score"] = 0
                        p["checkpoint"] = 0
                        p["checkpoint_score"] = 0
                        p["deaths"] = 0
                        p["alive"] = True
                        p["finished"] = False

                await broadcast(room)
                await send_notice(room, "Game reset to lobby.")

            elif message_type == "finish":
                async with room["lock"]:
                    player = room["players"].get(player_id)
                    if player is None:
                        continue
                    player["finished"] = False
                    room["ranking"] = sorted(
                        room["players"].values(),
                        key=lambda p: (p["score"], p["distance"], -p["deaths"]),
                        reverse=True,
                    )

                await broadcast(room)

    except (WebSocketDisconnect, Exception):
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
