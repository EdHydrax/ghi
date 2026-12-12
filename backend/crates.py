"""Lucky-block loot crates: limited-edition skins/themes with serial numbers,
plus player-to-player trading. Every roll is resolved server-side. No AI."""
import random
import uuid
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, public_user
from themes_catalog import crate_theme_items

router = APIRouter(prefix="/api", tags=["crates"])

RARITY_ORDER = ["common", "rare", "epic", "legendary", "mythic"]

# ---------------------------------------------------------------------------
# Limited-edition catalogue. These NEVER appear in the coin shop — crates only.
# `supply` is the total number of serials that will ever exist.
# ---------------------------------------------------------------------------
CRATE_ITEMS = [
    # common
    {"id": "ltd_bird_bubble", "slot": "bird", "name": "Bubble Bird", "rarity": "common", "supply": 400,
     "value": "#7ae7ff", "pattern": "dots", "alt": "#0b3b4a"},
    {"id": "ltd_snake_worm", "slot": "snake", "name": "Neon Worm", "rarity": "common", "supply": 400,
     "value": "#ff71ce", "pattern": "solid"},
    {"id": "ltd_paddle_glow", "slot": "paddle", "name": "Glowstick Paddle", "rarity": "common", "supply": 400,
     "value": "#45ff8f", "pattern": "stripes", "alt": "#073b22"},
    {"id": "ltd_table_arcade", "slot": "table", "name": "Arcade Carpet", "rarity": "common", "supply": 400,
     "value": "#1b0033", "pattern": "dots", "alt": "#ff2fb9"},

    # rare
    {"id": "ltd_site_frutiger", "slot": "site", "name": "Frutiger Aero", "rarity": "rare", "supply": 150,
     "value": "#7ae7ff", "pattern": "chrome", "alt": "#b6ff00"},
    {"id": "ltd_bird_ufo", "slot": "bird", "name": "UFO Bird", "rarity": "rare", "supply": 150,
     "value": "#2a1b5e", "pattern": "stars", "alt": "#00e5ff"},
    {"id": "ltd_snake_tiger", "slot": "snake", "name": "Tiger Snake", "rarity": "rare", "supply": 150,
     "value": "#ffbf00", "pattern": "stripes", "alt": "#1a1200"},
    {"id": "ltd_table_velvet", "slot": "table", "name": "Velvet Rope", "rarity": "rare", "supply": 150,
     "value": "#4a0d24", "pattern": "stripes", "alt": "#2a0715"},

    # epic
    {"id": "ltd_site_wii", "slot": "site", "name": "Wii Menu White", "rarity": "epic", "supply": 50,
     "value": "#f4f4f0", "pattern": "chrome", "alt": "#9fd6ff"},
    {"id": "ltd_site_flat", "slot": "site", "name": "Modern Flat", "rarity": "epic", "supply": 50,
     "value": "#2d7ff9", "pattern": "solid"},
    {"id": "ltd_bird_diamond", "slot": "bird", "name": "Diamond Bird", "rarity": "epic", "supply": 50,
     "value": "#dff6ff", "pattern": "chrome", "alt": "#69b7d6"},
    {"id": "ltd_bg_aurora", "slot": "bg", "name": "Aurora Sky", "rarity": "epic", "supply": 50,
     "value": "#06121f", "pattern": "stars", "alt": "#45ff8f"},

    # legendary
    {"id": "ltd_site_xbox", "slot": "site", "name": "Xbox Green", "rarity": "legendary", "supply": 15,
     "value": "#107c10", "pattern": "chrome", "alt": "#062f06"},
    {"id": "ltd_site_playstation", "slot": "site", "name": "PlayStation Blue", "rarity": "legendary", "supply": 15,
     "value": "#0070d1", "pattern": "chrome", "alt": "#00214d"},
    {"id": "ltd_snake_chrome", "slot": "snake", "name": "Chrome Serpent", "rarity": "legendary", "supply": 15,
     "value": "#dfe3e8", "pattern": "chrome", "alt": "#6a7484"},
    {"id": "ltd_bg_static", "slot": "bg", "name": "TV Static", "rarity": "legendary", "supply": 15,
     "value": "#101014", "pattern": "checker", "alt": "#2a2a33"},

    # mythic
    {"id": "ltd_site_edward", "slot": "site", "name": "Edward's Own", "rarity": "mythic", "supply": 5,
     "value": "#ff0066", "pattern": "rainbow"},
    {"id": "ltd_bird_void", "slot": "bird", "name": "Void Bird", "rarity": "mythic", "supply": 5,
     "value": "#05050a", "pattern": "stars", "alt": "#ff2fb9"},
    {"id": "ltd_table_obsidian", "slot": "table", "name": "Obsidian Royale", "rarity": "mythic", "supply": 5,
     "value": "#0c0c10", "pattern": "chrome", "alt": "#ffbf00"},
] + crate_theme_items()
# every whole-site theme has unlimited supply (serials still count up)
for _i in CRATE_ITEMS:
    if _i["slot"] == "site":
        _i["supply"] = None
CRATE_ITEMS_BY_ID = {i["id"]: i for i in CRATE_ITEMS}

CRATES = [
    {"id": "lucky_block", "name": "Lucky Block", "price": 500,
     "blurb": "the cheap thrill. mostly commons, tiny mythic chance.",
     "odds": {"common": 0.62, "rare": 0.27, "epic": 0.09, "legendary": 0.018, "mythic": 0.002}},
    {"id": "neon_crate", "name": "Neon Crate", "price": 1500,
     "blurb": "better rares, decent shot at an epic.",
     "odds": {"common": 0.40, "rare": 0.36, "epic": 0.17, "legendary": 0.06, "mythic": 0.01}},
    {"id": "mega_crate", "name": "Mega Crate", "price": 5000,
     "blurb": "for the high rollers. epics are the baseline.",
     "odds": {"common": 0.15, "rare": 0.30, "epic": 0.33, "legendary": 0.18, "mythic": 0.04}},
    {"id": "theme_vault", "name": "Theme Vault", "price": 2500, "pool": "themes",
     "blurb": "whole-site themes only. 50+ limited looks inside.",
     "odds": {"common": 0.45, "rare": 0.32, "epic": 0.16, "legendary": 0.06, "mythic": 0.01}},
    {"id": "pit_crate", "name": "Pit Lane Crate", "price": 3500, "pool": "motorsport",
     "blurb": "motorsport liveries only. box box, box box.",
     "odds": {"common": 0.30, "rare": 0.36, "epic": 0.22, "legendary": 0.10, "mythic": 0.02}},
    {"id": "champion_vault", "name": "Champion's Vault", "price": 15000,
     "blurb": "no commons. ever. a real shot at a mythic.",
     "odds": {"common": 0.0, "rare": 0.22, "epic": 0.40, "legendary": 0.28, "mythic": 0.10}},
]
CRATES_BY_ID = {c["id"]: c for c in CRATES}


async def next_serial(item_id: str) -> int:
    top = await db.editions.find_one({"item_id": item_id}, {"serial": 1}, sort=[("serial", -1)])
    return (top["serial"] if top else 0) + 1


def _in_pool(crate: dict, item: dict) -> bool:
    pool = crate.get("pool")
    if pool == "themes":
        return item["slot"] == "site"
    if pool == "motorsport":
        return (item.get("theme") or {}).get("style") == "motorsport"
    return True


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _minted_counts() -> dict:
    counts = {}
    pipeline = [{"$group": {"_id": "$item_id", "n": {"$sum": 1}}}]
    async for row in db.editions.aggregate(pipeline):
        counts[row["_id"]] = row["n"]
    return counts


def _edition_out(doc: dict) -> dict:
    item = CRATE_ITEMS_BY_ID.get(doc["item_id"], {})
    return {
        "id": doc["id"],
        "item_id": doc["item_id"],
        "name": item.get("name", doc["item_id"]),
        "slot": item.get("slot"),
        "rarity": doc.get("rarity"),
        "value": item.get("value"),
        "pattern": item.get("pattern"),
        "alt": item.get("alt"),
        "theme": item.get("theme"),
        "serial": doc["serial"],
        "supply": doc["supply"],
        "owner": doc.get("owner_username"),
        "minted_at": doc.get("minted_at"),
    }


@router.get("/crates")
async def list_crates():
    counts = await _minted_counts()
    items = []
    for i in CRATE_ITEMS:
        minted = counts.get(i["id"], 0)
        items.append({**i, "minted": minted,
                      "remaining": None if i["supply"] is None else max(0, i["supply"] - minted)})
    return {"crates": CRATES, "items": items, "rarities": RARITY_ORDER}


class OpenBody(BaseModel):
    crate_id: str


async def _available(crate: dict):
    counts = await _minted_counts()
    return {
        r: [i for i in CRATE_ITEMS
            if i["rarity"] == r and (i["supply"] is None or counts.get(i["id"], 0) < i["supply"]) and _in_pool(crate, i)]
        for r in RARITY_ORDER
    }


async def _roll_one(crate: dict, user: dict) -> dict:
    available = await _available(crate)
    roll = random.random()
    acc, rarity = 0.0, "common"
    for r in RARITY_ORDER:
        acc += crate["odds"].get(r, 0)
        if roll <= acc:
            rarity = r
            break

    # if that rarity is sold out, step down, then up, until something is left
    pool = available[rarity]
    if not pool:
        idx = RARITY_ORDER.index(rarity)
        for r in RARITY_ORDER[idx - 1::-1] + RARITY_ORDER[idx + 1:]:
            if available[r]:
                rarity, pool = r, available[r]
                break

    item = random.choice(pool)
    edition = {
        "id": str(uuid.uuid4()),
        "item_id": item["id"],
        "rarity": item["rarity"],
        "serial": await next_serial(item["id"]),
        "supply": item["supply"],
        "owner_id": str(user["_id"]),
        "owner_username": user["username"],
        "minted_at": _now(),
        "crate_id": crate["id"],
    }
    await db.editions.insert_one(dict(edition))
    await db.users.update_one({"_id": user["_id"]}, {"$addToSet": {"inventory": item["id"]}})
    dupes = await db.editions.count_documents({"item_id": item["id"], "owner_id": str(user["_id"])})
    return {"edition": _edition_out(edition), "rarity": item["rarity"], "duplicate": dupes > 1}


async def _pay_and_roll(crate_id: str, user: dict, count: int) -> list:
    crate = CRATES_BY_ID.get(crate_id)
    if not crate:
        raise HTTPException(status_code=404, detail="No such crate.")
    if not any((await _available(crate)).values()):
        raise HTTPException(status_code=400, detail="Every limited edition has been claimed. Trade for one instead.")
    cost = crate["price"] * count
    paid = await db.users.update_one({"_id": user["_id"], "coins": {"$gte": cost}}, {"$inc": {"coins": -cost}})
    if paid.modified_count == 0:
        raise HTTPException(status_code=400, detail="Not enough coins for that.")
    return [await _roll_one(crate, user) for _ in range(count)]


@router.post("/crates/open")
async def open_crate(body: OpenBody, user: dict = Depends(get_current_user)):
    result = (await _pay_and_roll(body.crate_id, user, 1))[0]
    result["user"] = public_user(await db.users.find_one({"_id": user["_id"]}))
    return result


@router.post("/crates/open-multi")
async def open_crate_multi(body: OpenBody, user: dict = Depends(get_current_user)):
    results = await _pay_and_roll(body.crate_id, user, 5)
    return {"results": results, "user": public_user(await db.users.find_one({"_id": user["_id"]}))}


@router.get("/crates/drops")
async def recent_drops(limit: int = 20):
    limit = max(1, min(int(limit), 50))
    docs = await db.editions.find({}, {"_id": 0}).sort("minted_at", -1).to_list(limit)
    return [_edition_out(d) for d in docs]


@router.get("/collection")
async def my_collection(user: dict = Depends(get_current_user)):
    docs = await db.editions.find({"owner_id": str(user["_id"])}, {"_id": 0}).sort("minted_at", -1).to_list(500)
    return [_edition_out(d) for d in docs]


# ---------------------------------------------------------------------------
# Trading — list an edition for coins, to one player or to the open market
# ---------------------------------------------------------------------------
class TradeBody(BaseModel):
    edition_id: str
    ask_coins: int = Field(ge=0, le=10_000_000)
    to_username: Optional[str] = None


def _trade_out(doc: dict) -> dict:
    item = CRATE_ITEMS_BY_ID.get(doc["item_id"], {})
    return {
        "id": doc["id"],
        "edition_id": doc["edition_id"],
        "item_id": doc["item_id"],
        "name": item.get("name", doc["item_id"]),
        "slot": item.get("slot"),
        "value": item.get("value"),
        "pattern": item.get("pattern"),
        "alt": item.get("alt"),
        "theme": item.get("theme"),
        "rarity": doc.get("rarity"),
        "serial": doc.get("serial"),
        "supply": doc.get("supply"),
        "ask_coins": doc["ask_coins"],
        "from_username": doc["from_username"],
        "to_username": doc.get("to_username"),
        "status": doc["status"],
        "created_at": doc["created_at"],
    }


@router.post("/trades")
async def create_trade(body: TradeBody, user: dict = Depends(get_current_user)):
    ed = await db.editions.find_one({"id": body.edition_id, "owner_id": str(user["_id"])})
    if not ed:
        raise HTTPException(status_code=404, detail="You don't own that edition.")
    existing = await db.trades.find_one({"edition_id": ed["id"], "status": "open"})
    if existing:
        raise HTTPException(status_code=400, detail="That edition is already listed.")

    to_username = None
    if body.to_username:
        target = await db.users.find_one({"username_lower": body.to_username.strip().lower()})
        if not target:
            raise HTTPException(status_code=404, detail="No player with that name.")
        if str(target["_id"]) == str(user["_id"]):
            raise HTTPException(status_code=400, detail="You can't trade with yourself.")
        to_username = target["username"]

    doc = {
        "id": str(uuid.uuid4()),
        "edition_id": ed["id"],
        "item_id": ed["item_id"],
        "rarity": ed["rarity"],
        "serial": ed["serial"],
        "supply": ed["supply"],
        "ask_coins": int(body.ask_coins),
        "from_id": str(user["_id"]),
        "from_username": user["username"],
        "to_username": to_username,
        "status": "open",
        "created_at": _now(),
    }
    await db.trades.insert_one(dict(doc))
    return _trade_out(doc)


@router.get("/trades")
async def list_trades(user: dict = Depends(get_current_user)):
    mine = await db.trades.find(
        {"from_id": str(user["_id"]), "status": "open"}, {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    incoming = await db.trades.find(
        {"to_username": user["username"], "status": "open"}, {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    market = await db.trades.find(
        {"to_username": None, "status": "open", "from_id": {"$ne": str(user["_id"])}}, {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    return {
        "outgoing": [_trade_out(d) for d in mine],
        "incoming": [_trade_out(d) for d in incoming],
        "market": [_trade_out(d) for d in market],
    }


@router.get("/trades/market")
async def public_market():
    docs = await db.trades.find({"to_username": None, "status": "open"}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return [_trade_out(d) for d in docs]


async def _sync_inventory(user_id: str, item_id: str):
    """Drop the cosmetic from a player's inventory once they own no serials of it."""
    left = await db.editions.count_documents({"item_id": item_id, "owner_id": user_id})
    if left:
        return
    item = CRATE_ITEMS_BY_ID.get(item_id, {})
    unset = {}
    doc = await db.users.find_one({"_id": ObjectId(user_id)})
    if doc and item and doc.get("equipped", {}).get(item.get("slot")) == item_id:
        unset[f"equipped.{item['slot']}"] = ""
    update = {"$pull": {"inventory": item_id}}
    if unset:
        update["$unset"] = unset
    await db.users.update_one({"_id": ObjectId(user_id)}, update)


@router.post("/trades/{trade_id}/accept")
async def accept_trade(trade_id: str, user: dict = Depends(get_current_user)):
    trade = await db.trades.find_one({"id": trade_id, "status": "open"})
    if not trade:
        raise HTTPException(status_code=404, detail="That trade is gone.")
    if trade["from_id"] == str(user["_id"]):
        raise HTTPException(status_code=400, detail="That's your own listing.")
    if trade.get("to_username") and trade["to_username"] != user["username"]:
        raise HTTPException(status_code=403, detail="That offer isn't for you.")

    ed = await db.editions.find_one({"id": trade["edition_id"]})
    if not ed or ed["owner_id"] != trade["from_id"]:
        await db.trades.update_one({"id": trade_id}, {"$set": {"status": "cancelled"}})
        raise HTTPException(status_code=400, detail="The seller no longer owns that edition.")

    price = int(trade["ask_coins"])
    if price:
        paid = await db.users.update_one(
            {"_id": user["_id"], "coins": {"$gte": price}}, {"$inc": {"coins": -price}}
        )
        if paid.modified_count == 0:
            raise HTTPException(status_code=400, detail="Not enough coins for that trade.")
        await db.users.update_one({"_id": ObjectId(trade["from_id"])}, {"$inc": {"coins": price}})

    await db.editions.update_one(
        {"id": ed["id"]},
        {"$set": {"owner_id": str(user["_id"]), "owner_username": user["username"]}},
    )
    await db.users.update_one({"_id": user["_id"]}, {"$addToSet": {"inventory": ed["item_id"]}})
    await _sync_inventory(trade["from_id"], ed["item_id"])
    await db.trades.update_one(
        {"id": trade_id},
        {"$set": {"status": "accepted", "to_username": user["username"], "closed_at": _now()}},
    )
    fresh = await db.users.find_one({"_id": user["_id"]})
    return {"ok": True, "user": public_user(fresh)}


@router.post("/trades/{trade_id}/cancel")
async def cancel_trade(trade_id: str, user: dict = Depends(get_current_user)):
    trade = await db.trades.find_one({"id": trade_id, "status": "open"})
    if not trade:
        raise HTTPException(status_code=404, detail="That trade is gone.")
    if trade["from_id"] != str(user["_id"]) and trade.get("to_username") != user["username"]:
        raise HTTPException(status_code=403, detail="Not your trade.")
    new_status = "cancelled" if trade["from_id"] == str(user["_id"]) else "declined"
    await db.trades.update_one({"id": trade_id}, {"$set": {"status": new_status, "closed_at": _now()}})
    return {"ok": True, "status": new_status}
