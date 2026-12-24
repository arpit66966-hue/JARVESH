
import asyncio
import random
import string
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

router = APIRouter()

rooms = {}
ROOM_DURATION_MIN = 1
ROOM_DURATION_MAX = 600  # 10 hours


class CreateRoom(BaseModel):
    mode: str = "solo"
    duration_minutes: int = Field(default=5, ge=1, le=ROOM_DURATION_MAX)


def make_code():
    return "".join(
        random.choices(string.ascii_uppercase + string.digits, k=5)
    )


def new_player(name):
    return {
        "name": name,
        "score": 0,
        "checkpoint": 0,
        "distance": 0,
        "alive": True
    }


def public_room(room):
    return {
        "code": room["code"],
        "mode": room["mode"],
        "status": room["status"],
        "duration_minutes": room["duration_minutes"],
        "remaining_seconds": max(
            0, room["end_time"] - int(time.time())
        ) if room["end_time"] else room["duration_minutes"] * 60,
        "players": room["players"]
    }


@router.get("/api/parkour/maps")
async def get_maps():
    return [{
        "id": "endless",
        "name": "Endless World",
        "endless": True
    }]


@router.post("/api/parkour/create")
async def create_room(data: CreateRoom):
    if data.mode not in ("solo", "multi"):
        return {"error": "Invalid mode"}

    code = make_code()

    while code in rooms:
        code = make_code()

    rooms[code] = {
        "code": code,
        "mode": data.mode,
        "status": "waiting",
        "duration_minutes": data.duration_minutes,
        "start_time": None,
        "end_time": None,
        "players": {},
        "connections": {}
    }

    return {
        "code": code,
        "mode": data.mode,
        "duration_minutes": data.duration_minutes
    }


async def broadcast(code):
    room = rooms.get(code)
    if not room:
        return

    data = {
        "type": "state",
        "room": public_room(room)
    }

    dead = []

    for pid, ws in room["connections"].items():
        try:
            await ws.send_json(data)
        except Exception:
            dead.append(pid)

    for pid in dead:
        room["connections"].pop(pid, None)


@router.websocket("/ws/parkour/{code}")
async def parkour_socket(ws: WebSocket, code: str, name: str = "Player"):
    await ws.accept()

    room = rooms.get(code.upper())

    if not room:
        await ws.send_json({
            "type": "error",
            "message": "Room nahi mila."
        })
        await ws.close()
        return

    code = code.upper()
    pid = str(id(ws))

    if room["mode"] == "multi" and len(room["players"]) >= 10:
        await ws.send_json({
            "type": "error",
            "message": "Room full hai."
        })
        await ws.close()
        return

    room["players"][pid] = new_player(name[:20])
    room["connections"][pid] = ws

    await ws.send_json({
        "type": "joined",
        "pid": pid,
        "code": code
    })

    await broadcast(code)

    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")

            if kind == "start":
                if room["status"] == "waiting":
                    room["status"] = "running"
                    room["start_time"] = int(time.time())
                    room["end_time"] = (
                        room["start_time"]
                        + room["duration_minutes"] * 60
                    )

                    await broadcast(code)

            elif kind == "progress":
                if room["status"] != "running":
                    continue

                player = room["players"].get(pid)
                if not player:
                    continue

                distance = max(
                    0,
                    min(100000000, int(msg.get("distance", 0)))
                )

                player["distance"] = distance

                # Har 100 distance par checkpoint.
                reached = distance // 100

                if reached > player["checkpoint"]:
                    player["checkpoint"] = reached
                    player["score"] = reached * 100

                await broadcast(code)

            elif kind == "death":
                player = room["players"].get(pid)

                if player:
                    # Sirf isi player ka score checkpoint par reset.
                    player["score"] = player["checkpoint"] * 100
                    player["distance"] = player["checkpoint"] * 100
                    player["alive"] = True

                    await ws.send_json({
                        "type": "respawn",
                        "distance": 0,
                        "score": player["score"],
                        "checkpoint": player["checkpoint"]
                    })

                    await broadcast(code)

            elif kind == "restart":
                player = room["players"].get(pid)

                if player:
                    player["distance"] = 0
                    player["score"] = 0
                    player["checkpoint"] = 0
                    player["alive"] = True

                    await broadcast(code)

            # Timer server par check hota hai.
            if (
                room["status"] == "running"
                and room["end_time"] is not None
                and int(time.time()) >= room["end_time"]
            ):
                room["status"] = "finished"
                await broadcast(code)

    except WebSocketDisconnect:
        room["connections"].pop(pid, None)
        room["players"].pop(pid, None)
        await broadcast(code)
