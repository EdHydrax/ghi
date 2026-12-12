"""Theme of the week (rotating discount) + style-set collection rewards."""
import random
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from database import db
from auth import get_current_user, public_user
from accounts import SHOP_ITEMS, _ITEMS_BY_ID
from themes_catalog import theme_style

router = APIRouter(prefix="/api", tags=["weekly"])

FEATURED_DISCOUNT = 0.4
SET_REWARD_PER_ITEM = 150
STYLE_SETS = {}
for _i in _ITEMS_BY_ID.values():
    _s = theme_style(_i) if _i["slot"] == "site" else None
    if _s and not _i.get("secret"):
        STYLE_SETS.setdefault(_s, []).append(_i["id"])


def _week():
    now = datetime.now(timezone.utc)
    y, w, _ = now.isocalendar()
    start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return f"{y}-W{w:02d}", start + timedelta(days=7)


def featured_item():
    key, ends = _week()
    pool = sorted(i["id"] for i in SHOP_ITEMS if i["slot"] == "site" and i["price"] > 0 and not i.get("secret"))
    return _ITEMS_BY_ID[random.Random(key).choice(pool)], key, ends


def featured_price(item_id: str, base: int) -> int:
    item, _, _ = featured_item()
    return int(round(base * (1 - FEATURED_DISCOUNT))) if item["id"] == item_id else base


@router.get("/shop/featured")
async def get_featured():
    item, key, ends = featured_item()
    override = await db.item_overrides.find_one({"_id": item["id"]})
    base = override["price"] if override else item["price"]
    return {"item": item, "week": key, "ends_at": ends.isoformat(), "discount": FEATURED_DISCOUNT,
            "base_price": base, "price": featured_price(item["id"], base)}


def _owned(user, item_id):
    item = _ITEMS_BY_ID[item_id]
    return (item.get("price") == 0 and not item.get("crate_only")) or item_id in user.get("inventory", [])


def _sets_for(user):
    claimed = set(user.get("claimed_sets", []))
    return [{"style": s, "items": ids, "owned": sum(_owned(user, i) for i in ids), "total": len(ids),
             "reward": len(ids) * SET_REWARD_PER_ITEM, "claimed": s in claimed} for s, ids in sorted(STYLE_SETS.items())]


@router.get("/collections/styles")
async def style_sets(user: dict = Depends(get_current_user)):
    return _sets_for(user)


class ClaimBody(BaseModel):
    style: str


@router.post("/collections/claim")
async def claim_set(body: ClaimBody, user: dict = Depends(get_current_user)):
    ids = STYLE_SETS.get(body.style)
    if not ids:
        raise HTTPException(status_code=404, detail="No such style set.")
    if not all(_owned(user, i) for i in ids):
        raise HTTPException(status_code=400, detail="You haven't collected the full set yet.")
    reward = len(ids) * SET_REWARD_PER_ITEM
    res = await db.users.update_one(
        {"_id": user["_id"], "claimed_sets": {"$ne": body.style}},
        {"$addToSet": {"claimed_sets": body.style}, "$inc": {"coins": reward}},
    )
    if res.modified_count == 0:
        raise HTTPException(status_code=409, detail="Already claimed.")
    fresh = await db.users.find_one({"_id": user["_id"]})
    return {"reward": reward, "user": public_user(fresh), "sets": _sets_for(fresh)}


class WishBody(BaseModel):
    item_id: str


@router.post("/wishlist/toggle")
async def toggle_wish(body: WishBody, user: dict = Depends(get_current_user)):
    item = _ITEMS_BY_ID.get(body.item_id)
    if not item or item["slot"] != "site":
        raise HTTPException(status_code=404, detail="Only themes can be wishlisted.")
    on = body.item_id not in user.get("wishlist", [])
    op = {"$addToSet": {"wishlist": body.item_id}} if on else {"$pull": {"wishlist": body.item_id}}
    await db.users.update_one({"_id": user["_id"]}, op)
    return {"on": on, "user": public_user(await db.users.find_one({"_id": user["_id"]}))}
