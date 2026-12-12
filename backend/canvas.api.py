"""Community pixel wall: one shared 64x64 canvas anybody logged in can paint on."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from database import db
from auth import get_current_user

router = APIRouter(prefix="/api", tags=["canvas"])

CANVAS_W = 64
CANVAS_H = 64
COOLDOWN_SECONDS = 5
PALETTE = [
    "#0a0a0b", "#f4f4f0", "#b6ff00", "#ff2fb9", "#00e5ff", "#ffbf00", "#ff5a3d", "#45ff8f",
    "#7a5cff", "#ff8ad1", "#2d7ff9", "#9b6b3f", "#6b7280", "#ffe89a", "#0f766e", "#7f1d1d",
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _canvas_doc() -> dict:
    doc = await db.canvas.find_one({"_id": "main"})
    if not doc:
        doc = {"_id": "main", "grid": [0] * (CANVAS_W * CANVAS_H)}
        await db.canvas.insert_one(dict(doc))
    return doc


@router.get("/canvas")
async def get_canvas():
    doc = await _canvas_doc()
    log = await db.canvas_log.find({}, {"_id": 0}).sort("at", -1).to_list(20)
    return {
        "w": CANVAS_W, "h": CANVAS_H, "palette": PALETTE,
        "grid": doc["grid"], "cooldown": COOLDOWN_SECONDS, "recent": log,
    }


class PixelBody(BaseModel):
    x: int
    y: int
    colour: int


@router.post("/canvas/pixel")
async def paint_pixel(body: PixelBody, user: dict = Depends(get_current_user)):
    if not (0 <= body.x < CANVAS_W and 0 <= body.y < CANVAS_H):
        raise HTTPException(status_code=400, detail="Off the canvas.")
    if not (0 <= body.colour < len(PALETTE)):
        raise HTTPException(status_code=400, detail="Unknown colour.")
    if not user.get("is_admin"):
        last = user.get("canvas_last")
        if last:
            waited = (_now() - datetime.fromisoformat(last)).total_seconds()
            if waited < COOLDOWN_SECONDS:
                raise HTTPException(status_code=429, detail=f"Hold on — {int(COOLDOWN_SECONDS - waited) + 1}s left.")

    await _canvas_doc()
    idx = body.y * CANVAS_W + body.x
    await db.canvas.update_one({"_id": "main"}, {"$set": {f"grid.{idx}": body.colour}})
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"canvas_last": _now().isoformat()}})
    await db.canvas_log.insert_one({
        "user": user["username"], "x": body.x, "y": body.y,
        "colour": body.colour, "at": _now().isoformat(),
    })
    return {"ok": True, "x": body.x, "y": body.y, "colour": body.colour, "cooldown": COOLDOWN_SECONDS}
