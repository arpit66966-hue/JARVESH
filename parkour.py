import asyncio
import math
import random
import secrets
import string
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel

router = APIRouter()
BASE_DIR = Path(__file__).resolve().parent

# ---------- Maps (choice) ----------
MAPS = {
    "city": {"name": "City Rush", "length": 240.0},
    "desert": {"name": "Desert Dash", "length": 180.0},
    "space": {"name": "Space Track", "length": 300.0},
}
DEFAULT_MAP = "city"

MAX_HUMANS = 10
COUNTDOWN_SECONDS = 3
TICK_SECONDS = 0.1
MAX_HUMAN_SPEED = 18.0  # units per second, anti-cheat cap for human progress
BOT_SPEEDS = {"easy": 9.0, "medium": 11.0, "hard": 13.5}
BOT_NAMES = ["Bot Alpha", "Bot Beta", "Bot Gamma"]
COLORS = [
    "#00e5ff", "#ff4d8d", "#ffd166", "#39ff88", "#b388ff",
    "#ff8c42", "#4dd2ff", "#ff6b6b", "#c3f53c", "#f7a8ff",
]
MODES = {"solo", "multi"}

rooms = {}  # {"ABC12": {"mode", "difficulty", "map_id", "length", "cps", "status", ...}}


class CreateBody(BaseModel):
    mode: str = "multi"
    difficulty: str = "medium"
    map_id: str = DEFAULT_MAP


def checkpoints_for(length):
    """Track ke 25%, 50%, 75% par checkpoints."""
    return [round(length * 0.25, 2), round(length * 0.5, 2), round(length * 0.75, 2)]


# ---------- Helpers ----------

def new_code():
    while True:
        code = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        if code not in rooms:
            return code


def now_ms():
    return int(time.time() * 1000)


def add_player(room, name, ws=None, bot=False):
    pid = secrets.token_hex(4)
    player = {
        "name": name,
        "color": COLORS[len(room["players"]) % len(COLORS)],
        "ws": ws,
        "bot": bot,
        "speed": 0.0,
        "distance": 0.0,
        "checkpoint": 0,
        "finished": False,
        "finish_ms": None,
        "last_t": 0.0,
    }
    if bot:
        base = BOT_SPEEDS[room["difficulty"]]
        player["speed"] = base * random.uniform(0.95, 1.05)
    room["players"][pid] = player
    return pid


def human_count(room):
    return sum(1 for p in room["players"].values() if not p["bot"])


def build_state(room):
    players = []
    for pid, p in room["players"].items():
        players.append({
            "pid": pid,
            "name": p["name"],
            "color": p["color"],
            "bot": p["bot"],
            "distance": round(p["distance"], 2),
            "checkpoint": p["checkpoint"],
            "finished": p["finished"],
            "finish_ms": p["finish_ms"],
            "is_host": room["host"] == pid,
        })
    return {
        "type": "state",
        "status": room["status"],
        "mode": room["mode"],
        "difficulty": room["difficulty"],
        "host": room["host"],
        "players": players,
        "ranking": room["ranking"],
        "winner": room["ranking"][0] if room["ranking"] else None,
        "start_ms": room["start_ms"],
        "track": {
            "id": room["map_id"],
            "name": MAPS[room["map_id"]]["name"],
            "length": room["length"],
            "checkpoints": room["cps"],
        },
    }


async def send(ws, payload):
    try:
        await ws.send_json(payload)
    except Exception:
        pass


async def broadcast_state(room):
    payload = build_state(room)
    for p in list(room["players"].values()):
        if p["ws"] is not None:
            await send(p["ws"], payload)


def finish_race(room):
    room["status"] = "finished"
    finished = sorted(
        (pid for pid, p in room["players"].items() if p["finished"]),
        key=lambda pid: room["players"][pid]["finish_ms"],
    )
    others = sorted(
        (pid for pid, p in room["players"].items() if not p["finished"]),
        key=lambda pid: room["players"][pid]["distance"],
        reverse=True,
    )
    room["ranking"] = finished + others


def check_progress(room, pid):
    p = room["players"].get(pid)
    if not p or p["finished"]:
        return

    cps = room["cps"]
    while p["checkpoint"] < len(cps) and p["distance"] >= cps[p["checkpoint"]]:
        p["checkpoint"] += 1

    if p["distance"] >= room["length"]:
        p["finished"] = True
        p["finish_ms"] = int((time.monotonic() - room["race_t0"]) * 1000)
        finish_race(room)


def reset_room(room):
    room["status"] = "lobby"
    room["ranking"] = []
    room["start_ms"] = None
    for p in room["players"].values():
        p["distance"] = 0.0
        p["checkpoint"] = 0
        p["finished"] = False
        p["finish_ms"] = None


# ---------- Race loop ----------

async def race_loop(code, room):
    last = time.monotonic()
    while rooms.get(code) is room and room["status"] == "racing":
        await asyncio.sleep(TICK_SECONDS)
        now = time.monotonic()
        dt = now - last
        last = now

        for pid, p in list(room["players"].items()):
            if room["status"] != "racing":
                break
            if p["bot"] and not p["finished"]:
                step = p["speed"] * dt * random.uniform(0.9, 1.1)
                p["distance"] = min(room["length"], p["distance"] + step)
                check_progress(room, pid)

        await broadcast_state(room)


async def run_race(code, room):
    await asyncio.sleep(COUNTDOWN_SECONDS)

    if rooms.get(code) is not room or room["status"] != "countdown":
        return

    room["status"] = "racing"
    room["race_t0"] = time.monotonic()
    for p in room["players"].values():
        p["last_t"] = room["race_t0"]

    await broadcast_state(room)
    await race_loop(code, room)


async def remove_player(code, pid):
    room = rooms.get(code)
    if room is None:
        return

    room["players"].pop(pid, None)
    humans = [k for k, p in room["players"].items() if not p["bot"]]

    if not humans:
        task = room.get("task")
        if task:
            task.cancel()
        rooms.pop(code, None)
        return

    if room["host"] == pid:
        room["host"] = humans[0]

    await broadcast_state(room)


# ---------- Routes ----------

@router.get("/parkour")
def parkour_page():
    return FileResponse(BASE_DIR / "static" / "parkour-rush.html")


@router.get("/api/parkour/maps")
def list_maps():
    return [
        {"id": mid, "name": m["name"], "length": m["length"]}
        for mid, m in MAPS.items()
    ]


@router.post("/api/parkour/create")
def create_parkour_room(body: CreateBody):
    if body.mode not in MODES:
        raise HTTPException(status_code=400, detail="Mode galat hai.")
    if body.difficulty not in BOT_SPEEDS:
        raise HTTPException(status_code=400, detail="Difficulty galat hai.")
    if body.map_id not in MAPS:
        raise HTTPException(status_code=400, detail="Map galat hai.")

    length = MAPS[body.map_id]["length"]
    code = new_code()
    room = {
        "mode": body.mode,
        "difficulty": body.difficulty,
        "map_id": body.map_id,
        "length": length,
        "cps": checkpoints_for(length),
        "status": "lobby",
        "host": None,
        "players": {},
        "ranking": [],
        "start_ms": None,
        "race_t0": 0.0,
        "task": None,
    }

    if body.mode == "solo":
        for name in BOT_NAMES:
            add_player(room, name, bot=True)

    rooms[code] = room
    return {
        "code": code,
        "mode": body.mode,
        "difficulty": body.difficulty,
        "map_id": body.map_id,
    }


@router.websocket("/ws/parkour/{code}")
async def parkour_socket(ws: WebSocket, code: str, name: str = "Player"):
    await ws.accept()
    code = code.upper()
    room = rooms.get(code)

    if room is None:
        await send(ws, {"type": "error", "message": "Room nahi mila. Code check karein."})
        await ws.close()
        return

    if room["mode"] == "solo" and human_count(room) >= 1:
        await send(ws, {"type": "error", "message": "Ye solo room already aapka hai. Doosre players join nahi kar sakte."})
        await ws.close()
        return

    if room["status"] in ("countdown", "racing"):
        await send(ws, {"type": "error", "message": "Race chal rahi hai. Khatam hone ke baad join karein."})
        await ws.close()
        return

    if human_count(room) >= MAX_HUMANS:
        await send(ws, {"type": "error", "message": "Ye room full hai (10 players)."})
        await ws.close()
        return

    clean_name = (name or "Player").strip()[:20] or "Player"
    pid = add_player(room, clean_name, ws=ws)

    if room["host"] is None:
        room["host"] = pid

    await send(ws, {
        "type": "joined",
        "pid": pid,
        "code": code,
        "mode": room["mode"],
        "difficulty": room["difficulty"],
        "map_id": room["map_id"],
        "is_host": room["host"] == pid,
    })
    await broadcast_state(room)

    try:
        while True:
            msg = await ws.receive_json()
            if not isinstance(msg, dict):
                continue

            kind = msg.get("type")

            if kind == "start":
                if room["host"] != pid or room["status"] != "lobby":
                    continue

                min_needed = 1 if room["mode"] == "solo" else 2
                if human_count(room) < min_needed:
                    await send(ws, {"type": "notice", "message": "Race shuru karne ke liye kam se kam 2 players chahiye."})
                    continue

                room["status"] = "countdown"
                room["start_ms"] = now_ms() + COUNTDOWN_SECONDS * 1000
                room["ranking"] = []
                room["task"] = asyncio.create_task(run_race(code, room))
                await broadcast_state(room)

            elif kind == "progress":
                if room["status"] != "racing":
                    continue

                p = room["players"].get(pid)
                if not p or p["finished"] or p["bot"]:
                    continue

                raw = msg.get("distance")
                if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
                    continue

                t = time.monotonic()
                dt = max(0.0, t - p["last_t"])
                p["last_t"] = t

                limit = p["distance"] + MAX_HUMAN_SPEED * dt + 1.0
                p["distance"] = min(max(p["distance"], min(float(raw), limit)), room["length"])
                check_progress(room, pid)

            elif kind == "restart":
                if room["host"] != pid or room["status"] != "finished":
                    continue
                reset_room(room)
                await broadcast_state(room)

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await remove_player(code, pid)
