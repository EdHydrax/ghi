"""Focus mode: server-verified study sessions that pay 1 coin per focused minute (daily cap)."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import db
from auth import get_current_user, public_user

router = APIRouter(prefix="/api", tags=["focus"])

DAILY_FOCUS_CAP = 240


class StartBody(BaseModel):
    minutes: int = Field(ge=1, le=180)
    label: str = Field(default="", max_length=60)


class CompleteBody(BaseModel):
    id: str


@router.post("/focus/start")
async def focus_start(body: StartBody, user: dict = Depends(get_current_user)):
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": str(user["_id"]),
        "minutes": body.minutes,
        "label": body.label.strip(),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "status": "running",
    }
    await db.focus_sessions.insert_one(dict(doc))
    return {"id": doc["id"], "started_at": doc["started_at"], "minutes": doc["minutes"]}


@router.post("/focus/complete")
async def focus_complete(body: CompleteBody, user: dict = Depends(get_current_user)):
    doc = await db.focus_sessions.find_one({"id": body.id, "user_id": str(user["_id"])}, {"_id": 0})
    if not doc or doc["status"] != "running":
        raise HTTPException(status_code=404, detail="No running focus session.")
    started = datetime.fromisoformat(doc["started_at"])
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    if elapsed < doc["minutes"] * 60 * 0.95:
        raise HTTPException(status_code=400, detail="Session isn't finished yet.")

    today = datetime.now(timezone.utc).date().isoformat()
    earned_today = 0
    async for s in db.focus_sessions.find({"user_id": str(user["_id"]), "status": "done", "day": today}, {"coins": 1}):
        earned_today += s.get("coins", 0)
    coins = max(0, min(doc["minutes"], DAILY_FOCUS_CAP - earned_today))

    res = await db.focus_sessions.update_one(
        {"id": body.id, "status": "running"},
        {"$set": {"status": "done", "coins": coins, "day": today,
                  "completed_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.modified_count == 0:
        raise HTTPException(status_code=409, detail="Session already claimed.")
    if coins:
        await db.users.update_one({"_id": user["_id"]}, {"$inc": {"coins": coins}})
    fresh = await db.users.find_one({"_id": user["_id"]})
    return {"coins": coins, "capped": coins < doc["minutes"], "user": public_user(fresh)}
