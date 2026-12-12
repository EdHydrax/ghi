"""Phase 1 extras: Super Wall of Fame, custom marquee, weekly/all-time
leaderboards, personal bests, and the Edward admin panel."""
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, get_optional_user, get_admin_user, public_user
from accounts import _ITEMS_BY_ID as ALL_ITEMS
from crates import CRATE_ITEMS_BY_ID, next_serial
import uuid

router = APIRouter(prefix="/api", tags=["extras"])

GAMES = ["snake", "flappy", "pong", "clicker", "whack", "minesweeper", "roulette",
         "reaction", "breakout", "bowling", "ttt", "flags", "slope", "golf", "wordle"]


# ---------------------------------------------------------------------------
# Leaderboards — weekly / all-time, expandable to top 35, + personal best
# ---------------------------------------------------------------------------
@router.get("/leaderboard/{game}")
async def leaderboard(game: str, period: str = "all", limit: int = 10):
    game = game.strip().lower()[:30]
    limit = max(1, min(int(limit), 35))
    query = {"game": game}
    if period == "week":
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        query["timestamp"] = {"$gte": cutoff}
    docs = await db.scores.find(query, {"_id": 0}).sort("score", -1).to_list(limit)
    return [{"handle": d["handle"], "score": d["score"], "timestamp": d["timestamp"]} for d in docs]


@router.get("/pb/{game}")
async def personal_best(game: str, user: Optional[dict] = Depends(get_optional_user)):
    if not user:
        return {"pb": None}
    game = game.strip().lower()[:30]
    doc = await db.scores.find_one(
        {"game": game, "handle": user["username"]}, sort=[("score", -1)]
    )
    return {"pb": doc["score"] if doc else None}


# ---------------------------------------------------------------------------
# Super Wall of Fame — the current #1 of each game, one name only (best game)
# ---------------------------------------------------------------------------
@router.get("/superwall")
async def superwall():
    best_by_name: dict = {}
    for g in GAMES:
        top = await db.scores.find_one({"game": g}, sort=[("score", -1)])
        if not top:
            continue
        handle = top["handle"]
        entry = {"handle": handle, "game": g, "score": top["score"]}
        if handle not in best_by_name or top["score"] > best_by_name[handle]["score"]:
            best_by_name[handle] = entry
    rows = sorted(best_by_name.values(), key=lambda r: r["score"], reverse=True)
    return rows


# ---------------------------------------------------------------------------
# Custom marquee (top-bar) message — admin controlled
# ---------------------------------------------------------------------------
@router.get("/marquee")
async def get_marquee():
    doc = await db.meta.find_one({"_id": "marquee"})
    if doc and doc.get("text"):
        return {"text": doc["text"]}
    return {"text": "\u2605 welcome \u2605 cool stuff inside \u2605 play the games, earn coins \u2605 hit / for secrets \u2605"}


class MarqueeBody(BaseModel):
    text: str = Field(max_length=280)


@router.post("/admin/marquee")
async def set_marquee(body: MarqueeBody, admin: dict = Depends(get_admin_user)):
    text = body.text.strip()
    await db.meta.update_one({"_id": "marquee"}, {"$set": {"text": text}}, upsert=True)
    return {"text": text}


# ---------------------------------------------------------------------------
# Admin panel — users, moderation, item pricing
# ---------------------------------------------------------------------------
@router.get("/admin/users")
async def admin_users(admin: dict = Depends(get_admin_user)):
    docs = await db.users.find({}).sort("coins", -1).to_list(500)
    return [{
        "id": str(d["_id"]),
        "username": d["username"],
        "coins": d.get("coins", 0),
        "is_admin": bool(d.get("is_admin", False)),
        "banned": bool(d.get("banned", False)),
        "avatar": d.get("avatar", "cat"),
        "inventory": d.get("inventory", []),
    } for d in docs]


class UserEdit(BaseModel):
    coins: Optional[int] = None
    banned: Optional[bool] = None
    is_admin: Optional[bool] = None
    username: Optional[str] = None
    give_item: Optional[str] = None
    take_item: Optional[str] = None


async def _mint_gift(item_id: str, target: dict):
    """Crate items given by an admin get a real serial so they show up in collections and can be traded."""
    item = CRATE_ITEMS_BY_ID.get(item_id)
    if not item:
        return
    minted = await db.editions.count_documents({"item_id": item_id})
    if item["supply"] is not None and minted >= item["supply"]:
        raise HTTPException(status_code=400, detail="That limited edition is sold out.")
    await db.editions.insert_one({
        "id": str(uuid.uuid4()), "item_id": item_id, "rarity": item["rarity"], "serial": await next_serial(item_id),
        "supply": item["supply"], "owner_id": str(target["_id"]), "owner_username": target["username"],
        "minted_at": datetime.now(timezone.utc).isoformat(), "crate_id": "admin_gift",
    })


@router.post("/admin/user/{user_id}")
async def admin_edit_user(user_id: str, body: UserEdit, admin: dict = Depends(get_admin_user)):
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Bad user id.")
    target = await db.users.find_one({"_id": oid})
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    sets, adds = {}, {}
    if body.coins is not None:
        sets["coins"] = max(0, min(int(body.coins), 100_000_000))
    if body.banned is not None:
        sets["banned"] = bool(body.banned)
    if body.is_admin is not None:
        sets["is_admin"] = bool(body.is_admin)
    if body.username:
        uname = body.username.strip()
        clash = await db.users.find_one({"username_lower": uname.lower()})
        if clash and str(clash["_id"]) != user_id:
            raise HTTPException(status_code=409, detail="Username taken.")
        sets["username"] = uname
        sets["username_lower"] = uname.lower()
    pulls, unsets = {}, {}
    if body.give_item:
        item_id = body.give_item.strip()
        if item_id not in ALL_ITEMS:
            raise HTTPException(status_code=404, detail="No such item.")
        adds["inventory"] = item_id
        await _mint_gift(item_id, target)
    if body.take_item:
        item_id = body.take_item.strip()
        pulls["inventory"] = item_id
        await db.editions.delete_many({"item_id": item_id, "owner_id": user_id})
        await db.trades.update_many({"item_id": item_id, "from_id": user_id, "status": "open"}, {"$set": {"status": "cancelled"}})
        item = ALL_ITEMS.get(item_id)
        if item and (target.get("equipped") or {}).get(item["slot"]) == item_id:
            unsets[f"equipped.{item['slot']}"] = ""

    update = {}
    if sets:
        update["$set"] = sets
    if adds:
        update["$addToSet"] = adds
    if pulls:
        update["$pull"] = pulls
    if unsets:
        update["$unset"] = unsets
    if update:
        await db.users.update_one({"_id": oid}, update)
    fresh = await db.users.find_one({"_id": oid})
    return public_user(fresh)


@router.delete("/admin/wall/{entry_id}")
async def admin_delete_wall(entry_id: str, admin: dict = Depends(get_admin_user)):
    res = await db.wall.delete_one({"id": entry_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Entry not found.")
    return {"ok": True}


@router.delete("/admin/guestbook/{entry_id}")
async def admin_delete_guestbook(entry_id: str, admin: dict = Depends(get_admin_user)):
    res = await db.guestbook.delete_one({"id": entry_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Entry not found.")
    return {"ok": True}


class PriceBody(BaseModel):
    item_id: str
    price: int


@router.post("/admin/item-price")
async def admin_item_price(body: PriceBody, admin: dict = Depends(get_admin_user)):
    price = max(0, min(int(body.price), 100_000_000))
    await db.item_overrides.update_one(
        {"_id": body.item_id}, {"$set": {"price": price}}, upsert=True
    )
    return {"item_id": body.item_id, "price": price}
