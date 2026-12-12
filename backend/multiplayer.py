"""Online versus: websocket matchmaking, Battleships (server-authoritative),
versus Tetris (relayed), CPU fallback opponents, wagers and the bounty board."""
import asyncio
import logging
import random
import string
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import chess
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from starlette.websockets import WebSocketState

from database import db
from auth import _user_from_token, get_current_user, get_optional_user, public_user

router = APIRouter(prefix="/api", tags=["versus"])
logger = logging.getLogger(__name__)

GAMES = ("battleships", "tetris", "ttt", "reaction", "pong", "bowling", "golf", "chess", "dragrace", "pool")
SCORE_GAMES = {"bowling": "high", "golf": "low", "dragrace": "low"}
WIN_COINS = 100
CPU_WIN_COINS = 10
MAX_WAGER = 1000
BOUNTY_STREAK = 3
BOUNTY_PER_STREAK = 100
BOUNTY_DAYS = 3
QUEUE_SECONDS = 15
SHIP_SIZES = [5, 4, 3, 3, 2]
GRID = 10


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso() -> str:
    return _now().isoformat()


def _code() -> str:
    return "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(5))


# ---------------------------------------------------------------------------
# Players / rooms (in memory)
# ---------------------------------------------------------------------------
class Player:
    def __init__(self, ws: Optional[WebSocket], uid: str, username: str, wager: int = 0, cpu: bool = False):
        self.ws = ws
        self.uid = uid
        self.username = username
        self.wager = max(0, min(int(wager or 0), MAX_WAGER))
        self.cpu = cpu
        self.ready = False
        self.ships = []            # battleships: [{"size": n, "cells": ["x,y", ...]}]
        self.hit_cells = set()     # cells of THIS player's board that were hit
        self.shots = set()
        self.cpu_targets = []
        self.score = 0
        self.done = False
        self.paddle = 180.0
        self.tetris_lines = 0
        self.tetris_pressure = 0   # simulated cpu stack height

    async def send(self, msg: dict):
        if self.cpu or not self.ws:
            return
        try:
            if self.ws.client_state == WebSocketState.CONNECTED:
                await self.ws.send_json(msg)
        except Exception as exc:
            logger.warning("send failed to %s: %r", self.username, exc)

    def out(self) -> dict:
        return {"id": self.uid, "username": self.username, "cpu": self.cpu}


def _task_done(task: asyncio.Task):
    if task.cancelled():
        return
    exc = task.exception()
    if exc:
        logger.error("versus background task failed: %r", exc, exc_info=exc)


class Room:
    def __init__(self, game: str, private: bool):
        self.id = str(uuid.uuid4())
        self.code = _code()
        self.game = game
        self.private = private
        self.players: list[Player] = []
        self.phase = "waiting"      # waiting | placing | playing | over
        self.turn: Optional[str] = None
        self.wager = 0
        self.diff = "medium"
        self.state: dict = {}       # per-game scratch space
        self.tasks: list[asyncio.Task] = []

    def other(self, p: Player) -> Optional[Player]:
        for q in self.players:
            if q is not p:
                return q
        return None

    def by_id(self, uid: str) -> Optional[Player]:
        return next((p for p in self.players if p.uid == uid), None)

    async def broadcast(self, msg: dict):
        for p in self.players:
            await p.send(msg)

    def cancel_tasks(self):
        try:
            cur = asyncio.current_task()
        except RuntimeError:
            cur = None
        for t in self.tasks:
            if t is not cur:
                t.cancel()
        self.tasks = []

    def spawn(self, coro):
        t = asyncio.create_task(coro)
        t.add_done_callback(_task_done)
        self.tasks.append(t)


ROOMS: dict[str, Room] = {}          # code -> room
QUEUE: dict[str, list[str]] = {g: [] for g in GAMES}   # game -> room codes waiting


def online_counts() -> dict:
    counts = {g: 0 for g in GAMES}
    for r in ROOMS.values():
        counts[r.game] = counts.get(r.game, 0) + sum(1 for p in r.players if not p.cpu)
    return counts


def _close_room(room: Room):
    room.cancel_tasks()
    ROOMS.pop(room.code, None)
    q = QUEUE.get(room.game, [])
    if room.code in q:
        q.remove(room.code)


# ---------------------------------------------------------------------------
# Coins / results / bounties
# ---------------------------------------------------------------------------
async def _coins(uid: str) -> int:
    doc = await db.users.find_one({"_id": ObjectId(uid)}, {"coins": 1})
    return int((doc or {}).get("coins", 0))


async def _active_bounty(uid: str) -> Optional[dict]:
    return await db.bounties.find_one({"user_id": uid, "active": True, "expires_at": {"$gt": _iso()}})


async def _refresh_bounty(uid: str, username: str, streak: int, game: str):
    if streak >= BOUNTY_STREAK:
        await db.bounties.update_one(
            {"user_id": uid},
            {"$set": {
                "user_id": uid, "username": username, "streak": streak, "game": game,
                "active": True, "created_at": _iso(),
                "expires_at": (_now() + timedelta(days=BOUNTY_DAYS)).isoformat(),
            }},
            upsert=True,
        )


async def _settle(room: Room, winner: Player, reason: str, loser_reason: Optional[str] = None):
    """Pay out, store the match, update streaks + bounties, tell both players."""
    if room.phase == "over":
        return
    room.phase = "over"
    room.cancel_tasks()
    loser = room.other(winner)
    vs_cpu = any(p.cpu for p in room.players)
    pot = room.wager * 2
    base = CPU_WIN_COINS if vs_cpu else WIN_COINS
    bonus = 0

    if not winner.cpu:
        streak = 0
        if not vs_cpu:
            # bounty slain?
            if loser and not loser.cpu:
                b = await _active_bounty(loser.uid)
                if b:
                    bonus = int(b.get("streak", BOUNTY_STREAK)) * BOUNTY_PER_STREAK
                    await db.bounties.update_one({"user_id": loser.uid}, {"$set": {"active": False}})
            wdoc = await db.users.find_one_and_update(
                {"_id": ObjectId(winner.uid)},
                {"$inc": {"online_wins": 1, "online_streak": 1}},
                return_document=True,
            )
            streak = int((wdoc or {}).get("online_streak", 1))
            await _refresh_bounty(winner.uid, winner.username, streak, room.game)
        await db.users.update_one({"_id": ObjectId(winner.uid)}, {"$inc": {"coins": base + bonus + pot}})
    if loser and not loser.cpu:
        if not vs_cpu:
            await db.users.update_one(
                {"_id": ObjectId(loser.uid)},
                {"$inc": {"online_losses": 1}, "$set": {"online_streak": 0}},
            )
            await db.bounties.update_one({"user_id": loser.uid}, {"$set": {"active": False}})

    await db.matches.insert_one({
        "id": room.id,
        "game": room.game,
        "mode": "cpu" if vs_cpu else ("private" if room.private else "quick"),
        "players": [p.out() for p in room.players],
        "winner_id": winner.uid,
        "winner": winner.username,
        "loser": loser.username if loser else None,
        "wager": room.wager,
        "reason": reason,
        "coins": base + bonus + pot,
        "bounty_bonus": bonus,
        "created_at": _iso(),
    })

    for p in room.players:
        won = p is winner
        payout = (base + bonus + pot) if won else 0
        await p.send({
            "type": "result",
            "winner_id": winner.uid,
            "winner": winner.username,
            "you_won": won,
            "reason": reason if won else (loser_reason or reason),
            "coins_awarded": payout,
            "wager": room.wager,
            "bounty_bonus": bonus if won else 0,
            "your_coins": await _coins(p.uid) if not p.cpu else 0,
        })
    _close_room(room)


async def _take_wagers(room: Room) -> None:
    """Escrow the agreed wager (min of both asks) once the match actually starts."""
    humans = [p for p in room.players if not p.cpu]
    if len(humans) < 2:
        room.wager = 0
        return
    want = min(p.wager for p in humans)
    if want <= 0:
        room.wager = 0
        return
    for p in humans:
        if await _coins(p.uid) < want:
            want = 0
            break
    if want <= 0:
        room.wager = 0
        await room.broadcast({"type": "info", "message": "wager skipped — not enough coins"})
        return
    room.wager = want
    for p in humans:
        await db.users.update_one({"_id": ObjectId(p.uid)}, {"$inc": {"coins": -want}})
    await room.broadcast({"type": "wager", "wager": want, "pot": want * 2})


# ---------------------------------------------------------------------------
# Battleships
# ---------------------------------------------------------------------------
def _validate_ships(raw) -> Optional[list]:
    if not isinstance(raw, list) or len(raw) != len(SHIP_SIZES):
        return None
    ships, used = [], set()
    for s in raw:
        cells = s.get("cells") if isinstance(s, dict) else None
        if not isinstance(cells, list) or not cells:
            return None
        norm = []
        for c in cells:
            if not (isinstance(c, list) and len(c) == 2):
                return None
            x, y = int(c[0]), int(c[1])
            if not (0 <= x < GRID and 0 <= y < GRID):
                return None
            key = f"{x},{y}"
            if key in used:
                return None
            used.add(key)
            norm.append(key)
        xs = {int(k.split(",")[0]) for k in norm}
        ys = {int(k.split(",")[1]) for k in norm}
        straight = (len(xs) == 1 and len(ys) == len(norm)) or (len(ys) == 1 and len(xs) == len(norm))
        span = (max(ys) - min(ys) + 1) if len(xs) == 1 else (max(xs) - min(xs) + 1)
        if not straight or span != len(norm):
            return None
        ships.append({"size": len(norm), "cells": norm})
    if sorted(s["size"] for s in ships) != sorted(SHIP_SIZES):
        return None
    return ships


def _random_ships() -> list:
    while True:
        used, ships = set(), []
        ok = True
        for size in SHIP_SIZES:
            for attempt in range(200):
                horiz = random.random() < 0.5
                x = random.randrange(GRID - (size if horiz else 0))
                y = random.randrange(GRID - (0 if horiz else size))
                cells = [f"{x + i},{y}" if horiz else f"{x},{y + i}" for i in range(size)]
                if any(c in used for c in cells):
                    continue
                used.update(cells)
                ships.append({"size": size, "cells": cells})
                break
            else:
                ok = False
                break
        if ok:
            return ships


def _bs_fire(target: Player, key: str) -> dict:
    hit = False
    sunk = 0
    for ship in target.ships:
        if key in ship["cells"]:
            hit = True
            target.hit_cells.add(key)
            if all(c in target.hit_cells for c in ship["cells"]):
                sunk = ship["size"]
            break
    dead = all(c in target.hit_cells for s in target.ships for c in s["cells"])
    return {"hit": hit, "sunk": sunk, "dead": dead}


async def _bs_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    room.turn = random.choice(room.players).uid
    await room.broadcast({"type": "start", "turn": room.turn, "grid": GRID, "ships": SHIP_SIZES})
    if room.by_id(room.turn).cpu:
        room.spawn(_cpu_turn(room))


async def _cpu_turn(room: Room):
    await asyncio.sleep(0.45)
    if room.phase != "playing":
        return
    cpu = next((p for p in room.players if p.cpu), None)
    human = room.other(cpu) if cpu else None
    if not cpu or not human or room.turn != cpu.uid:
        return
    key = None
    while cpu.cpu_targets:
        cand = cpu.cpu_targets.pop(0)
        if cand not in cpu.shots:
            key = cand
            break
    if not key:
        free = [f"{x},{y}" for x in range(GRID) for y in range(GRID) if f"{x},{y}" not in cpu.shots]
        if not free:
            return
        key = random.choice(free)
    cpu.shots.add(key)
    res = _bs_fire(human, key)
    if res["hit"]:
        x, y = (int(v) for v in key.split(","))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < GRID and 0 <= ny < GRID:
                cpu.cpu_targets.append(f"{nx},{ny}")
    room.turn = human.uid
    await room.broadcast({
        "type": "fire_result", "shooter": cpu.uid, "cell": key,
        "hit": res["hit"], "sunk": res["sunk"], "turn": room.turn,
    })
    if res["dead"]:
        await _settle(room, cpu, "all ships sunk")


async def _bs_handle(room: Room, me: Player, msg: dict):
    kind = msg.get("type")
    if kind == "place" and room.phase == "placing":
        ships = _validate_ships(msg.get("ships"))
        if not ships:
            await me.send({"type": "error", "message": "invalid fleet layout"})
            return
        me.ships = ships
        me.ready = True
        await me.send({"type": "placed"})
        opp = room.other(me)
        if opp:
            await opp.send({"type": "opponent_ready"})
            if opp.ready:
                await _bs_start(room)
        return

    if kind == "fire" and room.phase == "playing":
        if room.turn != me.uid:
            return
        try:
            x, y = int(msg["x"]), int(msg["y"])
        except Exception:
            return
        if not (0 <= x < GRID and 0 <= y < GRID):
            return
        key = f"{x},{y}"
        if key in me.shots:
            return
        me.shots.add(key)
        target = room.other(me)
        res = _bs_fire(target, key)
        room.turn = target.uid
        await room.broadcast({
            "type": "fire_result", "shooter": me.uid, "cell": key,
            "hit": res["hit"], "sunk": res["sunk"], "turn": room.turn,
        })
        if res["dead"]:
            await _settle(room, me, "all ships sunk")
        elif target.cpu:
            room.spawn(_cpu_turn(room))


# ---------------------------------------------------------------------------
# Versus Tetris (clients simulate, server relays + settles)
# ---------------------------------------------------------------------------
async def _tetris_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    await room.broadcast({"type": "start", "seed": random.randrange(1, 10_000_000)})
    cpu = next((p for p in room.players if p.cpu), None)
    if cpu:
        room.spawn(_cpu_tetris(room, cpu))


async def _cpu_tetris(room: Room, cpu: Player):
    human = room.other(cpu)
    lifespan = random.randint(90, 170)
    elapsed = 0
    while room.phase == "playing" and elapsed < lifespan:
        wait = random.uniform(7, 14)
        await asyncio.sleep(wait)
        elapsed += wait
        if room.phase != "playing":
            return
        cpu.tetris_lines += random.randint(1, 2)
        cpu.tetris_pressure = min(20, cpu.tetris_pressure + random.randint(0, 2))
        await human.send({"type": "opp_state", "lines": cpu.tetris_lines, "height": cpu.tetris_pressure, "cpu": True})
        if random.random() < 0.55:
            await human.send({"type": "garbage", "rows": 1})
        if cpu.tetris_pressure >= 20:
            await _settle(room, human, "opponent topped out")
            return
    if room.phase == "playing" and human:
        await _settle(room, human, "the cpu topped out")


async def _tetris_handle(room: Room, me: Player, msg: dict):
    kind = msg.get("type")
    opp = room.other(me)
    if kind == "state" and opp:
        me.tetris_lines = int(msg.get("lines") or 0)
        await opp.send({
            "type": "opp_state",
            "board": msg.get("board"),
            "lines": me.tetris_lines,
            "height": int(msg.get("height") or 0),
        })
    elif kind == "garbage" and opp:
        rows = max(1, min(int(msg.get("rows") or 1), 4))
        cpu = opp if opp.cpu else None
        if cpu:
            cpu.tetris_pressure = min(20, cpu.tetris_pressure + rows)
        else:
            await opp.send({"type": "garbage", "rows": rows})
    elif kind == "dead" and room.phase == "playing":
        if opp:
            await _settle(room, opp, "opponent topped out", loser_reason="you topped out")


async def _draw(room: Room, reason: str):
    """Nobody wins: refund the escrowed wagers and log the match."""
    if room.phase == "over":
        return
    room.phase = "over"
    room.cancel_tasks()
    for p in room.players:
        if not p.cpu and room.wager:
            await db.users.update_one({"_id": ObjectId(p.uid)}, {"$inc": {"coins": room.wager}})
    await db.matches.insert_one({
        "id": room.id,
        "game": room.game,
        "mode": "cpu" if any(p.cpu for p in room.players) else ("private" if room.private else "quick"),
        "players": [p.out() for p in room.players],
        "winner_id": None,
        "winner": "draw",
        "loser": None,
        "wager": room.wager,
        "reason": reason,
        "coins": 0,
        "bounty_bonus": 0,
        "created_at": _iso(),
    })
    for p in room.players:
        await p.send({
            "type": "result", "draw": True, "winner": "nobody", "you_won": False,
            "reason": reason, "coins_awarded": 0, "wager": room.wager, "bounty_bonus": 0,
            "your_coins": await _coins(p.uid) if not p.cpu else 0,
        })
    _close_room(room)


# ---------------------------------------------------------------------------
# Noughts & crosses (server-authoritative, first to 2 rounds)
# ---------------------------------------------------------------------------
TTT_LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]


def _ttt_winner(b: list) -> Optional[str]:
    for a, c, d in TTT_LINES:
        if b[a] and b[a] == b[c] == b[d]:
            return b[a]
    return "draw" if all(b) else None


async def _ttt_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    marks = {room.players[0].uid: "X", room.players[1].uid: "O"}
    room.state = {"board": [""] * 9, "marks": marks, "scores": {p.uid: 0 for p in room.players}, "round": 1}
    room.turn = room.players[0].uid
    await room.broadcast({
        "type": "start", "board": room.state["board"], "marks": marks,
        "turn": room.turn, "scores": room.state["scores"], "round": 1, "target": 2,
    })
    if room.by_id(room.turn).cpu:
        room.spawn(_ttt_cpu(room))


def _ttt_pick(board: list, mark: str, foe: str) -> int:
    free = [i for i, v in enumerate(board) if not v]
    for who in (mark, foe):
        for a, c, d in TTT_LINES:
            line = [board[a], board[c], board[d]]
            if line.count(who) == 2 and "" in line:
                return (a, c, d)[line.index("")]
    if 4 in free:
        return 4
    return random.choice(free)


async def _ttt_cpu(room: Room):
    await asyncio.sleep(0.6)
    cpu = next((p for p in room.players if p.cpu), None)
    if not cpu or room.phase != "playing" or room.turn != cpu.uid:
        return
    s = room.state
    mark = s["marks"][cpu.uid]
    foe = "O" if mark == "X" else "X"
    await _ttt_play(room, cpu, _ttt_pick(s["board"], mark, foe))


async def _ttt_play(room: Room, me: Player, i: int):
    s = room.state
    if not (0 <= i < 9) or s["board"][i]:
        return
    s["board"][i] = s["marks"][me.uid]
    w = _ttt_winner(s["board"])
    opp = room.other(me)
    if not w:
        room.turn = opp.uid
        await room.broadcast({"type": "board", "board": s["board"], "turn": room.turn})
        if opp.cpu:
            room.spawn(_ttt_cpu(room))
        return

    round_winner = None if w == "draw" else me.uid
    if round_winner:
        s["scores"][round_winner] += 1
    await room.broadcast({
        "type": "round", "board": s["board"], "winner": round_winner,
        "scores": s["scores"], "round": s["round"], "draw": w == "draw",
    })
    if round_winner and s["scores"][round_winner] >= 2:
        await _settle(room, me, "best of three", loser_reason="best of three")
        return
    s["round"] += 1
    s["board"] = [""] * 9
    starter = opp if round_winner else me
    room.turn = starter.uid
    await asyncio.sleep(1.4)
    if room.phase != "playing":
        return
    await room.broadcast({"type": "board", "board": s["board"], "turn": room.turn, "round": s["round"]})
    if starter.cpu:
        room.spawn(_ttt_cpu(room))


async def _ttt_handle(room: Room, me: Player, msg: dict):
    if msg.get("type") == "move" and room.phase == "playing" and room.turn == me.uid:
        try:
            await _ttt_play(room, me, int(msg.get("i")))
        except (TypeError, ValueError):
            pass


# ---------------------------------------------------------------------------
# Reaction duel (first to 3 rounds)
# ---------------------------------------------------------------------------
async def _reaction_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    room.state = {"scores": {p.uid: 0 for p in room.players}, "round": 0}
    await room.broadcast({"type": "start", "scores": room.state["scores"], "target": 3})
    room.spawn(_reaction_loop(room))


async def _reaction_loop(room: Room):
    while room.phase == "playing":
        s = room.state
        s["round"] += 1
        s["go"] = False
        s["settled"] = False
        s["event"] = asyncio.Event()
        await room.broadcast({"type": "arm", "round": s["round"], "scores": s["scores"]})
        await asyncio.sleep(random.uniform(1.6, 4.2))
        if room.phase != "playing" or s.get("settled"):
            if room.phase != "playing":
                return
        else:
            s["go"] = True
            s["t0"] = time.monotonic()
            await room.broadcast({"type": "go", "round": s["round"]})
            cpu = next((p for p in room.players if p.cpu), None)
            if cpu:
                room.spawn(_reaction_cpu(room, cpu))
            try:
                await asyncio.wait_for(s["event"].wait(), timeout=3.5)
            except asyncio.TimeoutError:
                if not s.get("settled"):
                    await room.broadcast({"type": "round", "winner": None, "scores": s["scores"], "timeout": True})
        if room.phase != "playing":
            return
        await asyncio.sleep(1.6)


async def _reaction_cpu(room: Room, cpu: Player):
    await asyncio.sleep(random.uniform(0.19, 0.46))
    if room.phase == "playing" and not room.state.get("settled"):
        await _reaction_click(room, cpu)


async def _reaction_click(room: Room, me: Player):
    s = room.state
    if s.get("settled") or room.phase != "playing":
        return
    s["settled"] = True
    opp = room.other(me)
    if not s.get("go"):
        winner, ms, false_start = opp, None, True
    else:
        winner, ms, false_start = me, int((time.monotonic() - s["t0"]) * 1000), False
    s["scores"][winner.uid] += 1
    await room.broadcast({
        "type": "round", "winner": winner.uid, "ms": ms,
        "false_start": false_start, "scores": s["scores"], "round": s["round"],
    })
    if s["scores"][winner.uid] >= 3:
        await _settle(room, winner, "best of five reactions", loser_reason="best of five reactions")
        return
    s["event"].set()


async def _reaction_handle(room: Room, me: Player, msg: dict):
    if msg.get("type") == "click":
        await _reaction_click(room, me)


# ---------------------------------------------------------------------------
# Pong (server-authoritative, first to 7)
# ---------------------------------------------------------------------------
PONG_W, PONG_H, PAD_H, PAD_W = 620, 360, 74, 12
PONG_TARGET = 7


async def _pong_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    sides = {room.players[0].uid: "left", room.players[1].uid: "right"}
    for p in room.players:
        p.paddle = PONG_H / 2
    room.state = {
        "sides": sides, "scores": {p.uid: 0 for p in room.players},
        "bx": PONG_W / 2, "by": PONG_H / 2, "vx": random.choice([-4.4, 4.4]), "vy": random.uniform(-2.6, 2.6),
    }
    await room.broadcast({
        "type": "start", "w": PONG_W, "h": PONG_H, "pad_h": PAD_H, "pad_w": PAD_W,
        "sides": sides, "scores": room.state["scores"], "target": PONG_TARGET,
    })
    room.spawn(_pong_loop(room))


def _pong_reset(s: dict, towards: int):
    s["bx"], s["by"] = PONG_W / 2, PONG_H / 2
    s["vx"] = 4.4 * towards
    s["vy"] = random.uniform(-2.6, 2.6)


async def _pong_loop(room: Room):
    s = room.state
    left = next(p for p in room.players if s["sides"][p.uid] == "left")
    right = next(p for p in room.players if s["sides"][p.uid] == "right")
    tick = 0
    while room.phase == "playing":
        await asyncio.sleep(1 / 30)
        tick += 1
        for p in (left, right):
            if p.cpu:
                target = s["by"] - PAD_H / 2 + random.uniform(-14, 14)
                p.paddle += max(-6.0, min(6.0, target - (p.paddle - PAD_H / 2))) * 0.6
                p.paddle = max(PAD_H / 2, min(PONG_H - PAD_H / 2, p.paddle))
        s["bx"] += s["vx"]
        s["by"] += s["vy"]
        if s["by"] < 6 or s["by"] > PONG_H - 6:
            s["vy"] *= -1
            s["by"] = max(6, min(PONG_H - 6, s["by"]))
        if s["bx"] <= PAD_W + 8 and abs(s["by"] - left.paddle) < PAD_H / 2 + 6 and s["vx"] < 0:
            s["vx"] = abs(s["vx"]) * 1.03
            s["vy"] += (s["by"] - left.paddle) * 0.06
        if s["bx"] >= PONG_W - PAD_W - 8 and abs(s["by"] - right.paddle) < PAD_H / 2 + 6 and s["vx"] > 0:
            s["vx"] = -abs(s["vx"]) * 1.03
            s["vy"] += (s["by"] - right.paddle) * 0.06
        scorer = None
        if s["bx"] < 0:
            scorer = right
        elif s["bx"] > PONG_W:
            scorer = left
        if scorer:
            s["scores"][scorer.uid] += 1
            _pong_reset(s, -1 if scorer is right else 1)
            await room.broadcast({"type": "point", "scores": s["scores"], "scorer": scorer.uid})
            if s["scores"][scorer.uid] >= PONG_TARGET:
                await _settle(room, scorer, f"{PONG_TARGET} points", loser_reason=f"{PONG_TARGET} points")
                return
            await asyncio.sleep(0.7)
        if tick % 1 == 0:
            await room.broadcast({
                "type": "tick", "bx": round(s["bx"], 1), "by": round(s["by"], 1),
                "paddles": {left.uid: round(left.paddle, 1), right.uid: round(right.paddle, 1)},
            })


async def _pong_handle(room: Room, me: Player, msg: dict):
    if msg.get("type") == "paddle":
        try:
            y = float(msg.get("y"))
        except (TypeError, ValueError):
            return
        me.paddle = max(PAD_H / 2, min(PONG_H - PAD_H / 2, y))


# ---------------------------------------------------------------------------
# Score duels: bowling (high wins), mini golf + drag race (low wins)
# ---------------------------------------------------------------------------
CPU_SCORES = {
    "bowling": lambda: random.randint(78, 158),
    "golf": lambda: random.randint(27, 42),
    "dragrace": lambda: round(random.uniform(10.8, 14.4), 2),
}


async def _score_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    room.state = {"final": {}}
    await room.broadcast({"type": "start", "objective": SCORE_GAMES[room.game]})
    if room.game == "dragrace":
        room.spawn(_drag_lights(room))
        return
    cpu = next((p for p in room.players if p.cpu), None)
    if cpu:
        room.spawn(_score_cpu(room, cpu))


async def _drag_lights(room: Room):
    """Christmas tree: both cars launch on the same GO."""
    for n in (3, 2, 1):
        await room.broadcast({"type": "lights", "count": n})
        await asyncio.sleep(1.0)
        if room.phase != "playing":
            return
    await room.broadcast({"type": "go"})
    cpu = next((p for p in room.players if p.cpu), None)
    if cpu:
        room.spawn(_score_cpu(room, cpu))


async def _score_cpu(room: Room, cpu: Player):
    human = room.other(cpu)
    total = CPU_SCORES[room.game]()
    steps = 10 if room.game != "dragrace" else 4
    for i in range(1, steps + 1):
        await asyncio.sleep(random.uniform(1.6, 3.4) if room.game != "dragrace" else 1.2)
        if room.phase != "playing":
            return
        marker = 402 * i / steps if room.game == "dragrace" else total * i / steps
        await human.send({
            "type": "opp_progress", "value": round(marker, 2),
            "step": i, "steps": steps, "cpu": True,
        })
    if room.phase == "playing":
        await _score_final(room, cpu, total)


async def _score_final(room: Room, me: Player, value: float):
    s = room.state
    if me.uid in s["final"]:
        return
    s["final"][me.uid] = value
    opp = room.other(me)
    if opp:
        await opp.send({"type": "opp_final", "value": value})
    await me.send({"type": "you_final", "value": value})
    if len(s["final"]) < 2:
        return
    a, b = room.players
    va, vb = s["final"][a.uid], s["final"][b.uid]
    if va == vb:
        await _draw(room, "dead heat")
        return
    high = SCORE_GAMES[room.game] == "high"
    winner = a if ((va > vb) if high else (va < vb)) else b
    label = {"bowling": "higher score", "golf": "fewer strokes", "dragrace": "faster run"}[room.game]
    await _settle(room, winner, label, loser_reason=label)


async def _score_handle(room: Room, me: Player, msg: dict):
    kind = msg.get("type")
    opp = room.other(me)
    if kind == "progress" and opp:
        await opp.send({
            "type": "opp_progress", "value": msg.get("value"),
            "step": msg.get("step"), "steps": msg.get("steps"), "note": msg.get("note"),
        })
    elif kind == "final" and room.phase == "playing":
        try:
            await _score_final(room, me, float(msg.get("value")))
        except (TypeError, ValueError):
            pass


# ---------------------------------------------------------------------------
# Chess (python-chess for legality, mini negamax CPU)
# ---------------------------------------------------------------------------
PIECE_VAL = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def _chess_eval(board: chess.Board) -> int:
    if board.is_checkmate():
        return -99999 if board.turn else 99999
    score = 0
    for sq, piece in board.piece_map().items():
        v = PIECE_VAL[piece.piece_type]
        score += v if piece.color == chess.WHITE else -v
    return score


def _negamax(board: chess.Board, depth: int, alpha: int, beta: int) -> int:
    if depth == 0 or board.is_game_over():
        ev = _chess_eval(board)
        return ev if board.turn == chess.WHITE else -ev
    best = -10 ** 9
    for mv in board.legal_moves:
        board.push(mv)
        val = -_negamax(board, depth - 1, -beta, -alpha)
        board.pop()
        if val > best:
            best = val
        alpha = max(alpha, val)
        if alpha >= beta:
            break
    return best


def _chess_choose(board: chess.Board, diff: str) -> chess.Move:
    moves = list(board.legal_moves)
    if diff == "easy":
        caps = [m for m in moves if board.is_capture(m)]
        return random.choice(caps if caps and random.random() < 0.4 else moves)
    depth = 1 if diff == "medium" else 2
    best, pick = -10 ** 9, moves[0]
    random.shuffle(moves)
    for mv in moves:
        board.push(mv)
        val = -_negamax(board, depth, -10 ** 9, 10 ** 9)
        board.pop()
        if val > best:
            best, pick = val, mv
    return pick


def _chess_payload(room: Room) -> dict:
    board: chess.Board = room.state["board"]
    return {
        "fen": board.fen(),
        "turn": room.turn,
        "legal": [m.uci() for m in board.legal_moves],
        "check": board.is_check(),
        "last": room.state.get("last"),
    }


async def _chess_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    board = chess.Board()
    room.state = {"board": board, "colors": {room.players[0].uid: "white", room.players[1].uid: "black"}}
    room.turn = room.players[0].uid
    await room.broadcast({"type": "start", "colors": room.state["colors"], **_chess_payload(room)})
    if room.by_id(room.turn).cpu:
        room.spawn(_chess_cpu(room))


async def _chess_outcome(room: Room, mover: Player) -> bool:
    board: chess.Board = room.state["board"]
    if not board.is_game_over():
        return False
    res = board.result()
    if res == "1/2-1/2":
        await _draw(room, "stalemate / draw")
    else:
        await _settle(room, mover, "checkmate", loser_reason="checkmate")
    return True


async def _chess_cpu(room: Room):
    await asyncio.sleep(0.5)
    cpu = next((p for p in room.players if p.cpu), None)
    if not cpu or room.phase != "playing" or room.turn != cpu.uid:
        return
    board: chess.Board = room.state["board"]
    mv = await asyncio.to_thread(_chess_choose, board.copy(), room.diff)
    if room.phase != "playing":
        return
    board.push(mv)
    room.state["last"] = mv.uci()
    room.turn = room.other(cpu).uid
    await room.broadcast({"type": "board", **_chess_payload(room)})
    await _chess_outcome(room, cpu)


async def _chess_handle(room: Room, me: Player, msg: dict):
    if msg.get("type") != "move" or room.phase != "playing" or room.turn != me.uid:
        return
    board: chess.Board = room.state["board"]
    try:
        mv = chess.Move.from_uci(str(msg.get("uci")))
    except ValueError:
        return
    if mv not in board.legal_moves:
        await me.send({"type": "error", "message": "illegal move"})
        return
    board.push(mv)
    room.state["last"] = mv.uci()
    opp = room.other(me)
    room.turn = opp.uid
    await room.broadcast({"type": "board", **_chess_payload(room)})
    if await _chess_outcome(room, me):
        return
    if opp.cpu:
        room.spawn(_chess_cpu(room))


# ---------------------------------------------------------------------------
# 8-ball pool: clients own the physics, the server owns the rules/turns
# ---------------------------------------------------------------------------
async def _pool_start(room: Room):
    room.phase = "playing"
    await _take_wagers(room)
    room.state = {
        "groups": {p.uid: None for p in room.players},
        "potted": [],
        "open": True,
        "ball_in_hand": False,
    }
    room.turn = room.players[0].uid
    await room.broadcast({
        "type": "start", "turn": room.turn, "groups": room.state["groups"],
        "breaker": room.turn, "cpu_side": next((p.uid for p in room.players if p.cpu), None),
    })


def _pool_group_of(n: int) -> Optional[str]:
    if n == 8:
        return "eight"
    if 1 <= n <= 7:
        return "solids"
    if 9 <= n <= 15:
        return "stripes"
    return None


async def _pool_handle(room: Room, me: Player, msg: dict):
    kind = msg.get("type")
    s = room.state
    opp = room.other(me)
    if room.phase != "playing" or not opp:
        return

    if kind == "shoot":
        await opp.send({"type": "opp_shoot", "angle": msg.get("angle"), "power": msg.get("power"),
                        "cue": msg.get("cue")})
        return
    if kind == "place":
        await opp.send({"type": "opp_place", "cue": msg.get("cue")})
        return
    if kind != "outcome":
        return

    # who actually took the shot (the human client also drives the CPU's turns)
    shooter = opp if (msg.get("for_cpu") and opp.cpu) else me
    if room.turn != shooter.uid:
        return
    other = room.other(shooter)
    potted = [int(n) for n in (msg.get("potted") or []) if isinstance(n, (int, float))]
    foul = bool(msg.get("foul"))
    s["potted"] = sorted(set(s["potted"] + [n for n in potted if n != 0]))

    my_group = s["groups"][shooter.uid]
    if s["open"] and not foul:
        first = next((n for n in potted if _pool_group_of(n) in ("solids", "stripes")), None)
        if first:
            my_group = _pool_group_of(first)
            s["groups"][shooter.uid] = my_group
            s["groups"][other.uid] = "stripes" if my_group == "solids" else "solids"
            s["open"] = False

    if 8 in potted:
        group_balls = range(1, 8) if my_group == "solids" else range(9, 16)
        cleared = my_group is not None and all(b in s["potted"] for b in group_balls)
        winner = shooter if (cleared and not foul) else other
        await room.broadcast({"type": "pool_state", "balls": msg.get("balls"), "potted": s["potted"],
                              "groups": s["groups"], "turn": None, "ball_in_hand": False})
        await _settle(room, winner, "black ball down" if winner is shooter else "black potted early",
                      loser_reason="black ball down")
        return

    kept_turn = bool(potted) and not foul and any(_pool_group_of(n) == my_group for n in potted)
    room.turn = shooter.uid if kept_turn else other.uid
    s["ball_in_hand"] = foul
    await room.broadcast({
        "type": "pool_state", "balls": msg.get("balls"), "potted": s["potted"],
        "groups": s["groups"], "turn": room.turn, "ball_in_hand": foul, "foul": foul,
        "shooter": shooter.uid,
    })


HANDLERS = {
    "battleships": _bs_handle,
    "tetris": _tetris_handle,
    "ttt": _ttt_handle,
    "reaction": _reaction_handle,
    "pong": _pong_handle,
    "chess": _chess_handle,
    "bowling": _score_handle,
    "golf": _score_handle,
    "dragrace": _score_handle,
    "pool": _pool_handle,
}


# ---------------------------------------------------------------------------
# Matchmaking + socket loop
# ---------------------------------------------------------------------------
async def _begin(room: Room):
    if room.game == "battleships":
        room.phase = "placing"
        await room.broadcast({"type": "placing", "grid": GRID, "ships": SHIP_SIZES})
    elif room.game == "tetris":
        await _tetris_start(room)
    elif room.game == "ttt":
        await _ttt_start(room)
    elif room.game == "reaction":
        await _reaction_start(room)
    elif room.game == "pong":
        await _pong_start(room)
    elif room.game == "chess":
        await _chess_start(room)
    elif room.game == "pool":
        await _pool_start(room)
    else:
        await _score_start(room)


async def _matched(room: Room):
    for p in room.players:
        opp = room.other(p)
        await p.send({
            "type": "matched", "room": room.code, "game": room.game,
            "you": p.out(), "opponent": opp.out() if opp else None,
        })
    await _begin(room)


async def _add_cpu(room: Room):
    if len(room.players) > 1 or room.phase != "waiting":
        return
    q = QUEUE.get(room.game, [])
    if room.code in q:
        q.remove(room.code)
    room.players.append(Player(None, f"cpu_{room.code}", "CPU", cpu=True))
    if room.game == "battleships":
        room.players[1].ships = _random_ships()
    room.players[1].ready = True
    await _matched(room)


async def _queue_countdown(room: Room):
    for left in range(QUEUE_SECONDS, 0, -1):
        await room.broadcast({"type": "queue", "seconds_left": left, "online": online_counts()})
        await asyncio.sleep(1)
        if room.phase != "waiting" or len(room.players) > 1:
            return
    await _add_cpu(room)


@router.websocket("/ws/versus")
async def versus_socket(ws: WebSocket):
    await ws.accept()
    token = ws.query_params.get("token")
    game = ws.query_params.get("game", "battleships")
    mode = ws.query_params.get("mode", "quick")
    code = (ws.query_params.get("room") or "").strip().upper()
    wager = ws.query_params.get("wager") or 0
    diff = ws.query_params.get("diff") or "medium"
    if game not in GAMES:
        await ws.send_json({"type": "error", "message": "unknown game"})
        await ws.close()
        return
    try:
        user = await _user_from_token(token or "")
    except Exception:
        await ws.send_json({"type": "error", "message": "log in to play online"})
        await ws.close()
        return

    me = Player(ws, str(user["_id"]), user["username"], wager=wager)
    room: Optional[Room] = None
    logger.info("versus connect user=%s game=%s mode=%s room=%s", me.username, game, mode, code)

    # already in a live room? kick the old socket out (one session per account)
    for r in list(ROOMS.values()):
        if any(p.uid == me.uid for p in r.players):
            dup = r.by_id(me.uid)
            if dup and dup.ws:
                try:
                    await dup.ws.close()
                except Exception:
                    pass
            opp = r.other(dup) if dup else None
            if r.phase == "playing" and opp:
                await _settle(r, opp, "opponent disconnected")
            else:
                if opp:
                    await opp.send({"type": "opponent_left", "message": "opponent disconnected"})
                _close_room(r)

    try:
        if mode == "solo":
            room = Room(game, True)
            room.diff = diff
            ROOMS[room.code] = room
            room.players.append(me)
            await _add_cpu(room)
        elif mode == "private" and code:
            room = ROOMS.get(code)
            if not room or room.game != game or len(room.players) >= 2 or room.phase != "waiting":
                await me.send({"type": "error", "message": "that room code isn't available"})
                await ws.close()
                return
            room.players.append(me)
            await _matched(room)
        elif mode == "private":
            room = Room(game, True)
            room.diff = diff
            ROOMS[room.code] = room
            room.players.append(me)
            await me.send({"type": "room_code", "room": room.code, "game": game})
        else:
            waiting = [ROOMS[c] for c in QUEUE.get(game, []) if c in ROOMS]
            waiting = [r for r in waiting if len(r.players) == 1 and r.phase == "waiting"
                       and r.players[0].uid != me.uid]
            if waiting:
                room = waiting[0]
                QUEUE[game].remove(room.code)
                room.players.append(me)
                await _matched(room)
            else:
                room = Room(game, False)
                room.diff = diff
                ROOMS[room.code] = room
                room.players.append(me)
                QUEUE[game].append(room.code)
                room.spawn(_queue_countdown(room))

        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            if kind == "ping":
                await me.send({"type": "pong"})
                continue
            if kind == "play_cpu":
                await _add_cpu(room)
                continue
            if kind == "quit":
                opp = room.other(me)
                if room.phase == "playing" and opp:
                    await _settle(room, opp, "opponent forfeited")
                else:
                    _close_room(room)
                    if opp:
                        await opp.send({"type": "opponent_left", "message": "opponent left"})
                break
            if room.game == "battleships":
                await _bs_handle(room, me, msg)
            else:
                await HANDLERS[room.game](room, me, msg)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("versus socket crashed (game=%s)", game)
    finally:
        if room and room.code in ROOMS:
            opp = room.other(me)
            if room.phase == "playing" and opp:
                await _settle(room, opp, "opponent disconnected")
            else:
                _close_room(room)
                if opp:
                    await opp.send({"type": "opponent_left", "message": "opponent left"})
        try:
            if ws.client_state == WebSocketState.CONNECTED:
                await ws.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# REST: bounty board, recent matches, my record
# ---------------------------------------------------------------------------
@router.get("/versus/bounties")
async def bounties():
    docs = await db.bounties.find(
        {"active": True, "expires_at": {"$gt": _iso()}}, {"_id": 0}
    ).sort("streak", -1).to_list(50)
    return {
        "bounties": [{
            "username": d["username"],
            "user_id": d["user_id"],
            "streak": d["streak"],
            "game": d.get("game"),
            "reward": int(d["streak"]) * BOUNTY_PER_STREAK,
            "expires_at": d["expires_at"],
        } for d in docs],
        "per_streak": BOUNTY_PER_STREAK,
        "min_streak": BOUNTY_STREAK,
    }


@router.get("/versus/matches")
async def recent_matches():
    docs = await db.matches.find({}, {"_id": 0}).sort("created_at", -1).to_list(20)
    return {"matches": docs}


@router.get("/versus/stats")
async def versus_stats(user: Optional[dict] = Depends(get_optional_user)):
    out = {
        "online": online_counts(),
        "win_coins": WIN_COINS,
        "cpu_win_coins": CPU_WIN_COINS,
        "max_wager": MAX_WAGER,
        "me": None,
    }
    if user:
        bounty = await _active_bounty(str(user["_id"]))
        out["me"] = {
            "wins": int(user.get("online_wins", 0)),
            "losses": int(user.get("online_losses", 0)),
            "streak": int(user.get("online_streak", 0)),
            "bountied": bool(bounty),
            "bounty_reward": int(bounty["streak"]) * BOUNTY_PER_STREAK if bounty else 0,
            "user": public_user(user),
        }
    return out


# ---------------------------------------------------------------------------
# Drag race garage: coin-bought upgrades saved on the account
# ---------------------------------------------------------------------------
GARAGE_PARTS = [
    {"id": "engine", "name": "ENGINE", "blurb": "more power, quicker revs", "base": 400},
    {"id": "tyres", "name": "TYRES", "blurb": "better launch, less wheelspin", "base": 300},
    {"id": "gearbox", "name": "GEARBOX", "blurb": "wider perfect-shift window", "base": 350},
    {"id": "nitro", "name": "NITRO", "blurb": "one big shove down the strip", "base": 500},
]
GARAGE_MAX = 5

CARS = [
    {"id": "fiesta", "name": "Ford Fiesta", "year": "2012", "price": 0,
     "power": 1.0, "top": 1.0, "grip": 1.0, "gears": 5, "blurb": "the starter shopping trolley"},
    {"id": "granada", "name": "Ford Granada Mk1", "year": "1974", "price": 3000,
     "power": 1.12, "top": 1.06, "grip": 0.85, "gears": 4, "blurb": "rear-drive classic, zero grip"},
    {"id": "discovery", "name": "Land Rover Discovery 1", "year": "1993", "price": 5000,
     "power": 1.05, "top": 0.95, "grip": 1.25, "gears": 5, "blurb": "heavy, grippy, stubborn"},
    {"id": "impreza", "name": "Subaru Impreza WRX", "year": "1998", "price": 14000,
     "power": 1.42, "top": 1.24, "grip": 1.3, "gears": 5, "blurb": "all-wheel-drive rocket launch"},
    {"id": "aventador", "name": "Lamborghini Aventador", "year": "2011", "price": 60000,
     "power": 1.85, "top": 1.55, "grip": 1.15, "gears": 7, "blurb": "v12, all noise, all speed"},
    {"id": "veyron", "name": "Bugatti Veyron", "year": "2005", "price": 150000,
     "power": 2.1, "top": 1.8, "grip": 1.35, "gears": 7, "blurb": "quad-turbo w16 madness"},
]
CARS_BY_ID = {c["id"]: c for c in CARS}
DEFAULT_CAR = "fiesta"


def _part_cost(base: int, level: int) -> int:
    return int(base * (level + 1))


def _garage_of(user: dict) -> dict:
    g = user.get("garage") or {}
    return {p["id"]: int(g.get(p["id"], 0)) for p in GARAGE_PARTS}


@router.get("/garage")
async def get_garage(user: dict = Depends(get_current_user)):
    levels = _garage_of(user)
    owned = set(user.get("cars") or []) | {DEFAULT_CAR}
    selected = user.get("car") if user.get("car") in owned else DEFAULT_CAR
    return {
        "levels": levels,
        "max_level": GARAGE_MAX,
        "coins": int(user.get("coins", 0)),
        "parts": [{**p, "level": levels[p["id"]],
                   "cost": _part_cost(p["base"], levels[p["id"]]) if levels[p["id"]] < GARAGE_MAX else None}
                  for p in GARAGE_PARTS],
        "cars": [{**c, "owned": c["id"] in owned, "selected": c["id"] == selected} for c in CARS],
        "car": selected,
    }


class CarBody(BaseModel):
    car: str


@router.post("/garage/car/buy")
async def buy_car(body: CarBody, user: dict = Depends(get_current_user)):
    car = CARS_BY_ID.get(body.car)
    if not car:
        raise HTTPException(status_code=404, detail="No such car.")
    owned = set(user.get("cars") or []) | {DEFAULT_CAR}
    if car["id"] in owned:
        raise HTTPException(status_code=400, detail="That one's already in your garage.")
    if int(user.get("coins", 0)) < car["price"]:
        raise HTTPException(status_code=400, detail=f"You need {car['price']} coins for that.")
    fresh = await db.users.find_one_and_update(
        {"_id": user["_id"]},
        {"$inc": {"coins": -car["price"]}, "$addToSet": {"cars": car["id"]}, "$set": {"car": car["id"]}},
        return_document=True,
    )
    return {"user": public_user(fresh), "car": car["id"], "spent": car["price"]}


@router.post("/garage/car/select")
async def select_car(body: CarBody, user: dict = Depends(get_current_user)):
    owned = set(user.get("cars") or []) | {DEFAULT_CAR}
    if body.car not in owned:
        raise HTTPException(status_code=400, detail="You don't own that car yet.")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"car": body.car}})
    return {"car": body.car}


class BuyPart(BaseModel):
    part: str


@router.post("/garage/buy")
async def buy_part(body: BuyPart, user: dict = Depends(get_current_user)):
    part = next((p for p in GARAGE_PARTS if p["id"] == body.part), None)
    if not part:
        raise HTTPException(status_code=404, detail="No such part.")
    levels = _garage_of(user)
    lvl = levels[part["id"]]
    if lvl >= GARAGE_MAX:
        raise HTTPException(status_code=400, detail="That part is already maxed out.")
    cost = _part_cost(part["base"], lvl)
    if int(user.get("coins", 0)) < cost:
        raise HTTPException(status_code=400, detail=f"You need {cost} coins for that.")
    fresh = await db.users.find_one_and_update(
        {"_id": user["_id"]},
        {"$inc": {"coins": -cost, f"garage.{part['id']}": 1}},
        return_document=True,
    )
    return {"user": public_user(fresh), "levels": _garage_of(fresh), "spent": cost}
