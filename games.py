import copy
import random
import string
from pathlib import Path

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel

try:
    import chess
except ImportError:  # python-chess install na ho to sirf chess band rahega
    chess = None

router = APIRouter()
BASE_DIR = Path(__file__).resolve().parent
rooms = {}  # {"ABC12": {"game", "mode", "state", "players"}}

GAMES = [
    {"id": "tictactoe", "name": "Tic Tac Toe", "emoji": "❌"},
    {"id": "connect4", "name": "Connect Four", "emoji": "🔴"},
    {"id": "rps", "name": "Rock Paper Scissors", "emoji": "✊"},
    {"id": "chess", "name": "Chess", "emoji": "♟️"},
    {"id": "hangman", "name": "Hangman", "emoji": "🔤"},
    {"id": "numguess", "name": "Number Guess", "emoji": "🔢"},
    {"id": "pvp", "name": "JARVESH PvP", "emoji": "⚔️", "url": "/pvp"},
    {"id": "race", "name": "3D Race", "emoji": "🏎️", "url": "/static/race.html"},
]
WORDS = ["python", "jarvesh", "robot", "kanpur", "computer", "keyboard", "internet", "rocket"]
WIN3 = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
RPS = ["rock", "paper", "scissors"]
RPS_BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}


def available_games():
    return [g for g in GAMES if g["id"] != "chess" or chess is not None]


def new_code():
    while True:
        code = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
        if code not in rooms:
            return code


def is_int(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


# ---------- Initial state ----------

def init_state(game, mode):
    solo = mode == "solo"
    if game == "tictactoe":
        return {"board": [""] * 9, "turn": "X", "winner": None, "line": [], "over": False}
    if game == "connect4":
        return {"board": [[""] * 7 for _ in range(6)], "turn": "X", "winner": None, "line": [], "over": False}
    if game == "rps":
        return {"picks": {"X": None, "O": None}, "winner": None, "over": False}
    if game == "chess":
        return {"fen": chess.Board().fen(), "turn": "X", "winner": None, "over": False, "last": None, "check": False}
    if game == "hangman":
        return {
            "phase": "play" if solo else "set",
            "word": random.choice(WORDS) if solo else "",
            "masked": "", "guessed": [], "misses": 0,
            "guesser": "X" if solo else "O",
            "winner": None, "over": False,
        }
    if game == "numguess":
        return {
            "phase": "play" if solo else "set",
            "secret": random.randint(1, 100) if solo else None,
            "history": [], "guesser": "X" if solo else "O",
            "winner": None, "over": False,
        }
    raise ValueError("Unknown game")


# ---------- Tic Tac Toe ----------

def ttt_check(b):
    for a, c, d in WIN3:
        if b[a] and b[a] == b[c] == b[d]:
            return b[a], [a, c, d]
    if all(b):
        return "draw", []
    return None, []


def ttt_apply(s, slot, d):
    if s["over"]:
        return "Game khatam ho chuka hai."
    if s["turn"] != slot:
        return "Abhi aapka turn nahi hai."
    i = d.get("index")
    if not is_int(i, 0, 8) or s["board"][i]:
        return "Ye chaal galat hai."
    s["board"][i] = slot
    w, line = ttt_check(s["board"])
    if w:
        s["winner"], s["line"], s["over"] = w, line, True
    else:
        s["turn"] = "O" if slot == "X" else "X"
    return None


def ttt_minimax(b, turn):
    w, _ = ttt_check(b)
    if w == "X":
        return 1
    if w == "O":
        return -1
    if w == "draw":
        return 0
    scores = []
    for i in range(9):
        if not b[i]:
            b[i] = turn
            scores.append(ttt_minimax(b, "O" if turn == "X" else "X"))
            b[i] = ""
    return max(scores) if turn == "X" else min(scores)


def ttt_best(board):
    best_score, best_i = None, None
    for i in range(9):
        if not board[i]:
            board[i] = "O"
            score = ttt_minimax(board, "X")
            board[i] = ""
            if best_score is None or score < best_score:
                best_score, best_i = score, i
    return best_i


# ---------- Connect Four ----------

def c4_row(b, col):
    for r in range(5, -1, -1):
        if not b[r][col]:
            return r
    return None


def c4_check(b):
    for r in range(6):
        for c in range(7):
            w = b[r][c]
            if not w:
                continue
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                cells = [(r + k * dr, c + k * dc) for k in range(4)]
                if all(0 <= y < 6 and 0 <= x < 7 and b[y][x] == w for y, x in cells):
                    return w, [list(p) for p in cells]
    if all(b[0][c] for c in range(7)):
        return "draw", []
    return None, []


def c4_apply(s, slot, d):
    if s["over"]:
        return "Game khatam ho chuka hai."
    if s["turn"] != slot:
        return "Abhi aapka turn nahi hai."
    col = d.get("col")
    if not is_int(col, 0, 6):
        return "Galat column."
    r = c4_row(s["board"], col)
    if r is None:
        return "Ye column bhar chuka hai."
    s["board"][r][col] = slot
    w, line = c4_check(s["board"])
    if w:
        s["winner"], s["line"], s["over"] = w, line, True
    else:
        s["turn"] = "O" if slot == "X" else "X"
    return None


def c4_bot(b):
    cols = [c for c in range(7) if c4_row(b, c) is not None]
    for who in ("O", "X"):  # pehle apni jeet, phir opponent ki jeet rokna
        for c in cols:
            r = c4_row(b, c)
            b[r][c] = who
            w, _ = c4_check(b)
            b[r][c] = ""
            if w == who:
                return c
    return random.choice(cols)


# ---------- Rock Paper Scissors ----------

def rps_apply(s, slot, d):
    if s["over"]:
        return "Round khatam. Play Again dabayein."
    choice = d.get("choice")
    if choice not in RPS:
        return "Galat choice."
    if s["picks"][slot]:
        return "Aap pehle hi choice kar chuke hain."
    s["picks"][slot] = choice
    if s["picks"]["X"] and s["picks"]["O"]:
        a, b = s["picks"]["X"], s["picks"]["O"]
        if a == b:
            s["winner"] = "draw"
        else:
            s["winner"] = "X" if RPS_BEATS[a] == b else "O"
        s["over"] = True
    return None


# ---------- Chess (python-chess) ----------

def parse_move(b, uci):
    for cand in (uci, uci + "q"):  # second try: pawn promotion (queen)
        try:
            m = chess.Move.from_uci(cand)
        except ValueError:
            continue
        if m in b.legal_moves:
            return m
    return None


def chess_apply(s, slot, d):
    if s["over"]:
        return "Game khatam ho chuka hai."
    b = chess.Board(s["fen"])
    if (b.turn == chess.WHITE) != (slot == "X"):
        return "Abhi aapka turn nahi hai."
    move = parse_move(b, str(d.get("uci", "")))
    if move is None:
        return "Ye chaal legal nahi hai."
    b.push(move)
    s["fen"], s["last"], s["check"] = b.fen(), move.uci(), b.is_check()
    s["turn"] = "X" if b.turn == chess.WHITE else "O"
    if b.is_checkmate():
        s["winner"] = "O" if b.turn == chess.WHITE else "X"
        s["over"] = True
    elif b.is_game_over():
        s["winner"], s["over"] = "draw", True
    return None


# ---------- Hangman ----------

def hang_apply(s, slot, d):
    if s["over"]:
        return "Game khatam ho chuka hai."
    if s["phase"] == "set":
        if slot != "X":
            return "Setter word set kar raha hai."
        w = str(d.get("word", "")).strip().lower()
        if len(w) < 3 or not all(c in string.ascii_lowercase for c in w):
            return "Word kam se kam 3 letters ka ho (sirf A-Z)."
        s["word"], s["phase"] = w, "play"
        return None
    if slot != s["guesser"]:
        return "Aap guess nahi kar sakte."
    letter = str(d.get("letter", "")).lower()[:1]
    if letter not in string.ascii_lowercase or letter in s["guessed"]:
        return "Ye letter pehle use ho chuka hai."
    s["guessed"].append(letter)
    if letter not in s["word"]:
        s["misses"] += 1
    if all(c in s["guessed"] for c in s["word"]):
        s["winner"], s["over"] = "guesser", True
    elif s["misses"] >= 6:
        s["winner"], s["over"] = "setter", True
    return None


# ---------- Number Guess ----------

def num_apply(s, slot, d):
    if s["over"]:
        return "Game khatam ho chuka hai."
    if s["phase"] == "set":
        if slot != "X":
            return "Setter number set kar raha hai."
        n = d.get("number")
        if not is_int(n, 1, 100):
            return "Number 1 se 100 ke beech hona chahiye."
        s["secret"], s["phase"] = n, "play"
        return None
    if slot != s["guesser"]:
        return "Aap guess nahi kar sakte."
    n = d.get("number")
    if not is_int(n, 1, 100):
        return "Number 1 se 100 ke beech hona chahiye."
    if n == s["secret"]:
        s["history"].append({"n": n, "hint": "Sahi!"})
        s["winner"], s["over"] = "guesser", True
    else:
        hint = "Number aur bada hai" if n < s["secret"] else "Number aur chhota hai"
        s["history"].append({"n": n, "hint": hint})
    return None


APPLY = {
    "tictactoe": ttt_apply,
    "connect4": c4_apply,
    "rps": rps_apply,
    "chess": chess_apply,
    "hangman": hang_apply,
    "numguess": num_apply,
}


def run_bot(room):
    """Solo mode mein computer (O) ki chaal."""
    game, s = room["game"], room["state"]
    if s["over"]:
        return
    if game == "rps" and s["picks"]["O"] is None:
        APPLY[game](s, "O", {"choice": random.choice(RPS)})
    elif game == "tictactoe" and s["turn"] == "O":
        APPLY[game](s, "O", {"index": ttt_best(s["board"])})
    elif game == "connect4" and s["turn"] == "O":
        APPLY[game](s, "O", {"col": c4_bot(s["board"])})
    elif game == "chess" and s["turn"] == "O":
        b = chess.Board(s["fen"])
        APPLY[game](s, "O", {"uci": random.choice(list(b.legal_moves)).uci()})


def make_view(room, slot):
    """Har player ko sirf wo data jo use dikhna chahiye."""
    game, s = room["game"], copy.deepcopy(room["state"])
    if game == "hangman":
        s["masked"] = " ".join(c if c in s["guessed"] else "_" for c in s["word"]) if s["word"] else ""
        if not s["over"]:
            s["word"] = ""
    if game == "numguess" and not s["over"]:
        s["secret"] = None
    if game == "rps" and not s["over"]:
        other = "O" if slot == "X" else "X"
        if s["picks"][other]:
            s["picks"][other] = "hidden"
    return s


async def broadcast(room):
    players = sorted(room["players"].keys())
    for slot, ws in list(room["players"].items()):
        try:
            await ws.send_json({
                "type": "state",
                "view": make_view(room, slot),
                "players": players,
            })
        except Exception:
            pass


# ---------- Routes ----------

class CreateBody(BaseModel):
    game: str
    mode: str = "multi"


@router.get("/games")
def games_page():
    return FileResponse(BASE_DIR / "static" / "games.html")


@router.get("/pvp")
def pvp_page():
    path = BASE_DIR / "static" / "pvp.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="pvp.html not found")
    return FileResponse(path)


@router.get("/parkour")
def parkour_page():
    path = BASE_DIR / "static" / "parkour-rush.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="parkour-rush.html not found")
    return FileResponse(path)


@router.get("/api/games")
def list_games():
    return available_games()


@router.post("/api/game/create")
def create_room(body: CreateBody):
    # url wali entries (pvp, race) alag page par khulti hain, unke room nahi bante
    room_games = {g["id"] for g in available_games() if "url" not in g}
    if body.game not in room_games:
        raise HTTPException(status_code=400, detail="Ye game available nahi hai.")
    if body.mode not in ("solo", "multi"):
        raise HTTPException(status_code=400, detail="Mode galat hai.")
    code = new_code()
    rooms[code] = {
        "game": body.game,
        "mode": body.mode,
        "state": init_state(body.game, body.mode),
        "players": {},
    }
    return {"code": code}


@router.websocket("/ws/game/{code}")
async def game_socket(ws: WebSocket, code: str):
    await ws.accept()
    code = code.upper()
    room = rooms.get(code)

    if room is None:
        await ws.send_json({"type": "error", "message": "Room nahi mila. Code check karein."})
        await ws.close()
        return

    if "X" not in room["players"]:
        slot = "X"
    elif room["mode"] == "multi" and "O" not in room["players"]:
        slot = "O"
    else:
        await ws.send_json({"type": "error", "message": "Ye room full hai."})
        await ws.close()
        return

    room["players"][slot] = ws
    await ws.send_json({
        "type": "joined", "slot": slot, "code": code,
        "game": room["game"], "mode": room["mode"],
    })
    await broadcast(room)

    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            data = msg.get("data") or {}

            if kind == "move":
                if room["mode"] == "multi" and len(room["players"]) < 2:
                    await ws.send_json({"type": "notice", "message": "Doosre player ka intezaar karein."})
                    continue
                err = APPLY[room["game"]](room["state"], slot, data)
                if err:
                    await ws.send_json({"type": "notice", "message": err})
                    continue
                if room["mode"] == "solo":
                    run_bot(room)
                await broadcast(room)

            elif kind == "reset":
                if room["state"]["over"]:
                    room["state"] = init_state(room["game"], room["mode"])
                    await broadcast(room)

    except WebSocketDisconnect:
        pass
    finally:
        if room["players"].get(slot) is ws:
            room["players"].pop(slot, None)
        if not room["players"]:
            rooms.pop(code, None)
        else:
            await broadcast(room)
