"""JARVESH multiplayer 3D race (server-authoritative, 20 ticks/s).

Each human input is queued and applied exactly once per tick; the server
echoes the last processed sequence number so the client can reconcile.
"""
import asyncio
import math
import random
import re
import secrets
import string
from collections import deque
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
DT = 1.0 / TICK_HZ
SEND_EVERY = 2
COUNTDOWN = 3.0
ALLOWED_LAPS = (1, 3, 5)
LOBBY_EXPIRE_S = 600
MAX_INBOX = 10

BASE_CAP = 62.0
OFF_CAP = 34.0
NITRO_VMAX = 92.0
NITRO_MULT = 1.8
NITRO_DRAIN = 28.0
NITRO_REGEN = 6.0
GRIP_ROAD = 7.5
GRIP_OFF = 3.0
GRIP_DRIFT = 2.6
RESTITUTION = 0.35
WALL_OUT = 1.22
WALL_IN = 0.8
CAR_R = 1.25
GRAV = 24.0
RAMP_STARTS = [0.95, 2.60, 4.25, 5.75]
RAMP_LEN = 12.0
RAMP_A = RAMP_LEN / 115.0
RAMP_H = 2.4
LAUNCH_BASE = 7.0
LAUNCH_K = 0.09
BOOST = 1.12
BOOST_CAP = 96.0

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


def clamp_radial(nx: float, nz: float):
    nd = math.hypot(nx / RX, nz / RZ)
    if nd > WALL_OUT:
        f = WALL_OUT / nd
        return nx * f, nz * f
    if 1e-6 < nd < WALL_IN:
        f = WALL_IN / nd
        return nx * f, nz * f
    return nx, nz


def ground_at(u: float):
    for i, s in enumerate(RAMP_STARTS):
        rel = (u - s) % TAU
        if rel < RAMP_A:
            return i, RAMP_H * rel / RAMP_A
    return -1, 0.0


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
    def __init__(self, cid: str, name: str, is_bot: bool, lane: float = 0.0, vmax: float = BASE_CAP):
        self.cid = cid
        self.name = name
        self.is_bot = is_bot
        self.lane = lane
        self.vmax = vmax
        self.phase = random.random() * 6
        self.grid_idx = 0
        self.inbox = deque()
        self.recv = 0
        self.seq = 0
        self.want_thr = False
        self.want_brk = False
        self.want_nit = False
        self.want_steer = 0.0
        self.reset()

    def reset(self):
        self.x = self.y = self.z = 0.0
        self.vy = 0.0
        self.yaw = 0.0
        self.u = self.a = 0.0
        self.speed = 0.0
        self.vl = 0.0
        self.steer = 0.0
        self.nitro = 100.0
        self.air = False
        self.ramp = -1
        self.cap = BASE_CAP
        self.finished = False

    def place_grid(self, idx: int):
        self.reset()
        self.grid_idx = idx
        a0 = FINISH0 - idx * GRID_STEP
        self.u = a0
        self.a = na(a0)
        self.x, self.z = ep(self.a, self.lane)
        self.yaw = tyaw(self.a)

    def restart(self):
        """Car ko apne grid slot par wapas bhejna (race ke dauran)."""
        self.inbox.clear()
        self.seq = self.recv
        self.place_grid(self.grid_idx)

    def place_xz(self, nx: float, nz: float):
        nx, nz = clamp_radial(nx, nz)
        a2 = angle_of(nx, nz)
        dd = a2 - self.a
        if dd > math.pi:
            dd -= TAU
        elif dd < -math.pi:
            dd += TAU
        self.u += dd
        self.a = a2
        self.x, self.z = nx, nz

    def move(self):
        fx, fz = math.sin(self.yaw), math.cos(self.yaw)
        rx, rz = math.cos(self.yaw), -math.sin(self.yaw)
        nx = self.x + (fx * self.speed + rx * self.vl) * DT
        nz = self.z + (fz * self.speed + rz * self.vl) * DT
        nd = math.hypot(nx / RX, nz / RZ)
        if nd > WALL_OUT or nd < WALL_IN:
            gx, gz = nx / (RX * RX), nz / (RZ * RZ)
            gl = math.hypot(gx, gz) or 1.0
            gx, gz = gx / gl, gz / gl
            if nd < WALL_IN:
                gx, gz = -gx, -gz
            vx = fx * self.speed + rx * self.vl
            vz = fz * self.speed + rz * self.vl
            dot = vx * gx + vz * gz
            if dot > 0:
                vx -= (1 + RESTITUTION) * dot * gx
                vz -= (1 + RESTITUTION) * dot * gz
                self.speed = (vx * fx + vz * fz) * 0.97
                self.vl = vx * rx + vz * rz
        self.place_xz(nx, nz)

    def post(self):
        gi, gh = ground_at(self.u)
        if self.air:
            self.vy -= GRAV * DT
            self.y += self.vy * DT
            if self.vy <= 0 and self.y <= gh:
                self.air = False
                self.y = gh
                self.vy = 0.0
                if gi >= 0:
                    self.ramp = gi
        elif self.ramp >= 0 and gi != self.ramp:
            self.air = True
            self.vy = LAUNCH_BASE + max(self.speed, 0) * LAUNCH_K
            self.y = RAMP_H
            self.ramp = -1
            self.speed = min(self.speed * BOOST, BOOST_CAP)
            self.cap = BOOST_CAP
        else:
            self.y = gh
            self.ramp = gi

    def apply(self, inp: dict):
        self.want_thr = inp["thr"]
        self.want_brk = inp["brk"]
        self.want_nit = inp["nit"]
        self.want_steer = inp["steer"]
        self.seq = inp["seq"]

    def step_human(self):
        if self.finished:
            thr, brk, tgt, nit = False, True, 0.0, False
        else:
            thr, brk, tgt, nit = self.want_thr, self.want_brk, self.want_steer, self.want_nit
        self.steer += (tgt - self.steer) * min(1.0, 6 * DT)
        d = math.hypot(self.x / RX, self.z / RZ)
        on_road = abs(d - 1) < 0.1
        if self.cap > BASE_CAP:
            self.cap += (BASE_CAP - self.cap) * min(1.0, 0.5 * DT)
        vmax = self.cap if (on_road or self.air) else OFF_CAP
        boost = nit and thr and self.nitro > 0
        if boost:
            self.nitro = max(0.0, self.nitro - NITRO_DRAIN * DT)
            vmax = max(vmax, NITRO_VMAX)
        else:
            self.nitro = min(100.0, self.nitro + NITRO_REGEN * DT)
        if thr:
            self.speed += 24 * (1 - self.speed / vmax) * DT * 2.2 * (NITRO_MULT if boost else 1.0) * (0.35 if self.air else 1.0)
        self.speed -= self.speed * (0.05 if on_road else 0.4) * DT * (0.3 if self.air else 1.0)
        if brk:
            self.speed = max(0.0, self.speed - 50 * DT)
        self.speed = min(self.speed, vmax)
        sp = max(self.speed, 0.0)
        yaw_rate = self.steer * min(1.0, sp / 18) * 1.8 * (0.5 if self.air else 1.0)
        self.yaw += yaw_rate * DT
        self.vl += sp * yaw_rate * DT * 0.9
        drifting = brk and abs(self.steer) > 0.4 and self.speed > 25
        grip = GRIP_DRIFT if drifting else (GRIP_ROAD if on_road else GRIP_OFF)
        if self.air:
            grip = 0.5
        self.vl *= math.exp(-grip * DT)
        self.move()
        self.post()

    def step_bot(self, t: float):
        if self.finished:
            self.speed *= 0.995
        else:
            corner = 0.8 + 0.2 * abs(math.sin(self.a))
            v = self.vmax * corner * (0.97 + 0.03 * math.sin(t * 1.3 + self.phase))
            if random.random() < 0.0004:
                v *= 0.55
            self.speed += (v - self.speed) * min(1.0, 2 * DT)
        self.vl = 0.0
        self.u += self.speed * DT / 115.0
        self.a = na(self.u)
        self.x, self.z = ep(self.a, self.lane)
        self.yaw = tyaw(self.a)
        self.post()


def resolve_collisions(cars):
    items = list(cars)
    for i in range(len(items)):
        a = items[i]
        for j in range(i + 1, len(items)):
            b = items[j]
            if a.air or b.air:
                continue
            dx, dz = a.x - b.x, a.z - b.z
            dist = math.hypot(dx, dz)
            if dist < 0.001 or dist >= 2 * CAR_R:
                continue
            push = (2 * CAR_R - dist) / 2
            nx, nz = dx / dist, dz / dist
            a.place_xz(a.x + nx * push, a.z + nz * push)
            b.place_xz(b.x - nx * push, b.z - nz * push)
            a.speed *= 0.9
            b.speed *= 0.9


def me_state(c: Car) -> dict:
    return {
        "type": "me", "seq": c.seq, "fin": int(c.finished),
        "x": c.x, "y": c.y, "z": c.z, "yaw": c.yaw,
        "speed": c.speed, "vl": c.vl, "steer": c.steer,
        "u": c.u, "a": c.a, "vy": c.vy, "air": c.air,
        "ramp": c.ramp, "cap": c.cap, "nitro": c.nitro,
    }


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
                c.cid, int(c.is_bot),
                round(c.x, 2), round(c.y, 2), round(c.z, 2),
                round(c.yaw, 3), round(c.speed, 1), round(c.steer, 2),
                round(c.u, 3), lap, int(c.finished),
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

    async def send_me(self):
        for cid, ws in list(self.humans.items()):
            car = self.cars.get(cid)
            if car is None:
                continue
            try:
                await ws.send_json(me_state(car))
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
            c.recv = 0
            c.seq = 0
            c.inbox.clear()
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

    def tick(self):
        self.t += DT
        if self.state == "countdown":
            self.countdown -= DT
            if self.countdown <= 0:
                self.countdown = 0.0
                self.state = "racing"
            return
        if self.state != "racing":
            return
        finish_line = FINISH0 + self.laps * TAU
        for c in self.cars.values():
            if c.is_bot:
                c.step_bot(self.t)
            else:
                if c.inbox:
                    c.apply(c.inbox.popleft())
                c.step_human()
        resolve_collisions(self.cars.values())
        for c in self.cars.values():
            if not c.finished and c.u >= finish_line:
                c.finished = True
                self.order.append(c.name)
        if self.cars and all(c.finished for c in self.cars.values()):
            self.state = "done"

    async def run(self):
        n = 0
        while self.state in ("countdown", "racing") and self.humans:
            self.tick()
            n += 1
            if n % SEND_EVERY == 0 or self.state != "racing":
                await self.send_all(self.snapshot())
                await self.send_me()
            if self.state == "done":
                await self.send_all({"type": "result", "order": self.order})
                break
            await asyncio.sleep(DT)
        if not self.humans:
            rooms.pop(self.code, None)

    def add_human(self, ws: WebSocket, name: str) -> str:
        cid = secrets.token_hex(3)
        self.humans[cid] = ws
        self.cars[cid] = Car(cid, name, False, lane=0.0, vmax=BASE_CAP)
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
            if car:
                car.is_bot = True
                car.want_thr = car.want_brk = car.want_nit = False
                car.inbox.clear()
            if not self.humans:
                rooms.pop(self.code, None)

    async def handle(self, cid: str, msg):
        if not isinstance(msg, dict):
            return
        kind = msg.get("type")
        car = self.cars.get(cid)

        if kind == "input":
            if car and not car.is_bot and self.state == "racing":
                try:
                    seq = int(msg.get("seq", 0))
                    steer = max(-1.0, min(1.0, float(msg.get("steer", 0))))
                except (TypeError, ValueError):
                    return
                car.recv = max(car.recv, seq)
                car.inbox.append({
                    "seq": seq,
                    "thr": bool(msg.get("thr")),
                    "brk": bool(msg.get("brk")),
                    "nit": bool(msg.get("nit")),
                    "steer": steer,
                })
                while len(car.inbox) > MAX_INBOX:
                    car.inbox.popleft()

        elif kind == "restart":
            if car and not car.is_bot and self.state == "racing" and not car.finished:
                car.restart()
                ws = self.humans.get(cid)
                if ws is not None:
                    try:
                        await ws.send_json(me_state(car))
                    except Exception:
                        pass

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
