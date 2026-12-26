"""JARVESH multiplayer 3D race.

Server-authoritative: the server runs physics for every car (human + bots)
and broadcasts compact snapshots. Clients only send inputs (throttle, brake, steer).
Rooms are kept in memory and reset when the server restarts.
"""
import asyncio
import math
import random
import re
import secrets
import string
from typing import Dict, Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

router = APIRouter()

RX, RZ = 140.0, 90.0
TAU = 2 * math.pi
FINISH0 = 0.2
GRID_STEP = 0.07
MAX_CARS = 100
TICK_HZ = 20
SEND_EVERY = 2            # snapshots go out at 10 per second
COUNTDOWN = 3.0
ALLOWED_LAPS = (1, 3, 5)
LOBBY_EXPIRE_S = 600

rooms: Dict[str, "Room"] = {}


def ep(a: float, off: float = 0.0):
    return (RX - off) * math.cos(a), (RZ - off) * math.sin(a)


def tyaw(a: float) -> float:
    return math.atan2(-RX * math.sin(a), RZ * math.cos(a))


def na(a: float) -> float:
    a %= TAU
    return a + TAU if a < 0 else a


def angle_of(x: float, z: float) -> float:
    return na(math.atan2(z / RZ, x / RX))


def clean_name(raw) -> str:
    name = re.sub(r"[\x00-\x1f<>]", "", str(raw or ""))[:20].strip()
    return name or "Player"


def new_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        if code not in rooms:
            return code


class Car:
    def __init__(self, cid: str, name: str, is_bot: bool, lane: float = 0.0, vmax: float = 62.0):
        self.cid = cid
        self.name = name
        self.is_bot = is_bot
        self.lane = lane
        self.vmax = vmax
        self.phase = random.random() * 6
        self.x = 0.0
        self.z = 0.0
        self.yaw = 0.0
        self.u = 0.0
        self.a = 0.0
        self.speed = 0.0
        self.steer = 0.0
        self.want_thr = False
        self.want_brk = False
        self.want_steer = 0.0
        self.finished = False

    def place_grid(self, idx: int):
        a0 = FINISH0 - idx * GRID_STEP
        self.u = a0
        self.a = na(a0)
        self.x, self.z = ep(self.a, self.lane)
        self.yaw = tyaw(self.a)
        self.speed = 0.0
        self.steer = 0.0
        self.finished = False

    def _advance(self, nx: float, nz: float):
        nd = math.hypot(nx / RX, nz / RZ)
        if nd > 1.22 or nd < 0.8:                       # barrier hit
            f = (1.22 if nd > 1.22 else 0.8) / nd
            nx *= f
            nz *= f
            self.speed *= 0.6
        self.x, self.z = nx, nz
        a2 = angle_of(nx, nz)
        dd = a2 - self.a
        if dd > math.pi:
            dd -= TAU
        elif dd < -math.pi:
            dd += TAU
        self.u += dd
        self.a = a2

    def step_human(self, dt: float):
        if self.finished:
            thr, brk, target = False, True, 0.0
        else:
            thr, brk, target = self.want_thr, self.want_brk, self.want_steer
        self.steer += (target - self.steer) * min(1.0, 6 * dt)
        d = math.hypot(self.x / RX, self.z / RZ)
        on_road = abs(d - 1) < 0.1
        vmax = 62.0 if on_road else 34.0
        if thr:
            self.speed += 24 * (1 - self.speed / vmax) * dt * 2.2
        self.speed -= self.speed * (0.05 if on_road else 0.4) * dt
        if brk:
            self.speed = max(0.0, self.speed - 50 * dt)
        self.speed = min(self.speed, vmax)
        self.yaw += self.steer * min(1.0, self.speed / 18) * 1.8 * dt
        self._advance(
            self.x + math.sin(self.yaw) * self.speed * dt,
            self.z + math.cos(self.yaw) * self.speed * dt,
        )

    def step_bot(self, dt: float, t: float):
        if self.finished:
            self.speed *= 0.995
        else:
            corner = 0.8 + 0.2 * abs(math.sin(self.a))  # slower in corners
            v = self.vmax * corner * (0.97 + 0.03 * math.sin(t * 1.3 + self.phase))
            if random.random() < 0.0004:                 # occasional mistake
                v *= 0.55
            self.speed += (v - self.speed) * min(1.0, 2 * dt)
        self.u += self.speed * dt / 115.0
        self.a = na(self.u)
        self.x, self.z = ep(self.a, self.lane)
        self.yaw = tyaw(self.a)


class Room:
    def __init__(self, code: str, laps: int, bots: int):
        self.code = code
        self.laps = laps
        self.bots = bots
        self.state = "lobby"
        self.humans: Dict[str, WebSocket] = {}
        self.cars: Dict[str, Car] = {}
        self.host: Optional[str] = None
        self.order: list = []
        self.countdown = 0.0
        self.t = 0.0
        self.task: Optional[asyncio.Task] = None

    def lobby_payload(self) -> dict:
        return {
            "type": "lobby",
            "code": self.code,
            "host": self.host,
            "state": self.state,
            "laps": self.laps,
            "bots": self.bots,
            "players": [
                {"id": cid, "name": self.cars[cid].name}
                for cid in self.humans if cid in self.cars
            ],
        }

    def snapshot(self) -> dict:
        cars = []
        for c in self.cars.values():
            lap = min(self.laps, max(1, int((c.u - FINISH0) // TAU) + 1))
            cars.append([
                c.cid, int(c.is_bot), round(c.x, 2), round(c.z, 2), round(c.yaw, 3),
                round(c.speed, 1), round(c.steer, 2), round(c.u, 3), lap, int(c.finished),
            ])
        return {
            "type": "state",
            "state": self.state,
            "countdown": round(max(0.0, self.countdown), 2),
            "laps": self.laps,
            "cars": cars,
        }

    async def send_all(self, payload: dict):
        for ws in list(self.humans.values()):
            try:
                await ws.send_json(payload)
            except Exception:
                pass

    async def broadcast_lobby(self):
        await self.send_all(self.lobby_payload())

    def start(self):
        for cid in [k for k, c in self.cars.items() if c.is_bot]:
            del self.cars[cid]
        human_ids = [cid for cid in self.humans if cid in self.cars]
        self.bots = min(self.bots, MAX_CARS - len(human_ids))
        for i, cid in enumerate(human_ids):
            c = self.cars[cid]
            c.is_bot = False
            c.place_grid(i)
        for j in range(self.bots):
            c = Car(f"b{j}", f"Bot {j + 1}", True,
                    lane=((j % 3) - 1) * 4.0, vmax=42 + random.random() * 14)
            c.place_grid(len(human_ids) + j)
            self.cars[c.cid] = c
        self.order = []
        self.countdown = COUNTDOWN
        self.t = 0.0
        self.state = "countdown"

    def tick(self, dt: float):
        self.t += dt
        if self.state == "countdown":
            self.countdown -= dt
            if self.countdown <= 0:
                self.countdown = 0.0
                self.state = "racing"
            return
        if self.state != "racing":
            return
        finish_line = FINISH0 + self.laps * TAU
        for c in self.cars.values():
            if c.is_bot:
                c.step_bot(dt, self.t)
            else:
                c.step_human(dt)
            if not c.finished and c.u >= finish_line:
                c.finished = True
                self.order.append(c.name)
        if self.cars and all(c.finished for c in self.cars.values()):
            self.state = "done"

    async def run(self):
        dt = 1.0 / TICK_HZ
        n = 0
        while self.state in ("countdown", "racing") and self.humans:
            self.tick(dt)
            n += 1
            if n % SEND_EVERY == 0 or self.state != "racing":
                await self.send_all(self.snapshot())
            if self.state == "done":
                await self.send_all({"type": "result", "order": self.order})
                break
            await asyncio.sleep(dt)
        if not self.humans:
            rooms.pop(self.code, None)

    def add_human(self, ws: WebSocket, name: str) -> str:
        cid = secrets.token_hex(3)
        self.humans[cid] = ws
        self.cars[cid] = Car(cid, name, False, lane=0.0, vmax=62.0)
        if self.host is None:
            self.host = cid
        return cid

    async def remove_human(self, cid: str):
        self.humans.pop(cid, None)
        if self.state == "lobby":
            self.cars.pop(cid, None)
            if not self.humans:
                rooms.pop(self.code, None)
                return
            if self.host == cid:
                self.host = next(iter(self.humans))
            await self.broadcast_lobby()
        else:
            car = self.cars.get(cid)
            if car:                      # AI takes over the leaver's car
                car.is_bot = True
                car.want_thr = False
                car.want_brk = False
            if not self.humans:
                rooms.pop(self.code, None)

    async def handle(self, cid: str, msg):
        if not isinstance(msg, dict):
            return
        kind = msg.get("type")
        if kind == "input":
            car = self.cars.get(cid)
            if car and not car.is_bot and self.state in ("countdown", "racing"):
                car.want_thr = bool(msg.get("thr"))
                car.want_brk = bool(msg.get("brk"))
                try:
                    car.want_steer = max(-1.0, min(1.0, float(msg.get("steer", 0))))
                except (TypeError, ValueError):
                    car.want_steer = 0.0
        elif kind == "config" and cid == self.host and self.state == "lobby":
            try:
                laps = int(msg.get("laps", self.laps))
                bots = int(msg.get("bots", self.bots))
            except (TypeError, ValueError):
                return
            if laps in ALLOWED_LAPS:
                self.laps = laps
            self.bots = max(0, min(bots, MAX_CARS - len(self.humans)))
            await self.broadcast_lobby()
        elif kind == "start" and cid == self.host and self.state == "lobby" and self.humans:
            self.start()
            self.task = asyncio.create_task(self.run())


class CreateRoom(BaseModel):
    laps: int = 3
    bots: int = 5


async def _expire_lobby(code: str):
    await asyncio.sleep(LOBBY_EXPIRE_S)
    room = rooms.get(code)
    if room and room.state == "lobby" and not room.humans:
        rooms.pop(code, None)


@router.post("/api/race/create")
async def create_race(data: CreateRoom):
    if data.laps not in ALLOWED_LAPS:
        raise HTTPException(status_code=400, detail="laps must be 1, 3 or 5")
    if not 0 <= data.bots <= MAX_CARS - 1:
        raise HTTPException(status_code=400, detail="bots out of range")
    code = new_code()
    rooms[code] = Room(code, data.laps, data.bots)
    asyncio.create_task(_expire_lobby(code))
    return {"success": True, "room_id": code, "room_link": f"/static/race.html?room={code}"}


@router.get("/api/race/{code}")
async def race_info(code: str):
    room = rooms.get(code.upper())
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    return {
        "success": True,
        "state": room.state,
        "players": len(room.humans),
        "bots": room.bots,
        "laps": room.laps,
    }


@router.websocket("/ws/race/{code}")
async def race_socket(websocket: WebSocket, code: str):
    room = rooms.get(code.upper())
    if room is None:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    if room.state != "lobby":
        await websocket.send_json({"type": "error", "message": "Race already started"})
        await websocket.close(code=1008)
        return
    if len(room.humans) + room.bots >= MAX_CARS:
        await websocket.send_json({"type": "error", "message": "Room full (100 cars)"})
        await websocket.close(code=1008)
        return

    cid = room.add_human(websocket, clean_name(websocket.query_params.get("name")))
    try:
        await websocket.send_json({"type": "you", "cid": cid})
        await room.broadcast_lobby()
        while True:
            msg = await websocket.receive_json()
            await room.handle(cid, msg)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        await room.remove_human(cid)
