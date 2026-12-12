"""Username + password auth (JWT). Tokens are returned in the body and also set as cookies."""
import os
import re
import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Request, Response, Depends
from pydantic import BaseModel, Field

from database import db

JWT_ALGORITHM = "HS256"
ACCESS_MINUTES = 60 * 24 * 14  # long-lived: this is a playground site
START_COINS = 500
DAILY_COINS = 200
MAX_LOGIN_FAILS = 5
LOCKOUT_SECONDS = 15 * 60

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,20}$")

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _secret() -> str:
    return os.environ["JWT_SECRET"]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: str, username: str) -> str:
    payload = {
        "sub": user_id,
        "username": username,
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_MINUTES),
    }
    return jwt.encode(payload, _secret(), algorithm=JWT_ALGORITHM)


def public_user(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "username": doc["username"],
        "coins": doc.get("coins", 0),
        "inventory": doc.get("inventory", []),
        "equipped": doc.get("equipped", {}),
        "last_daily": doc.get("last_daily"),
        "is_admin": bool(doc.get("is_admin", False)),
        "avatar": doc.get("avatar", "cat"),
        "wishlist": doc.get("wishlist", []),
    }


def _token_from_request(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return request.cookies.get("access_token")


async def _user_from_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, _secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired — log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid session.")
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid session.")
    doc = await db.users.find_one({"_id": ObjectId(payload["sub"])})
    if not doc:
        raise HTTPException(status_code=401, detail="Account not found.")
    return doc


async def get_current_user(request: Request) -> dict:
    token = _token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not logged in.")
    return await _user_from_token(token)


async def get_optional_user(request: Request) -> Optional[dict]:
    token = _token_from_request(request)
    if not token:
        return None
    try:
        return await _user_from_token(token)
    except HTTPException:
        return None


async def get_admin_user(request: Request) -> dict:
    user = await get_current_user(request)
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admins only.")
    return user


class Credentials(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


def _set_cookie(response: Response, token: str):
    response.set_cookie(
        key="access_token", value=token, httponly=True, secure=True,
        samesite="none", max_age=ACCESS_MINUTES * 60, path="/",
    )


async def _lockout_key(request: Request, username: str) -> str:
    fwd = request.headers.get("x-forwarded-for")
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
    return f"{ip}:{username}"


@router.post("/register")
async def register(body: Credentials, request: Request, response: Response):
    username = body.username.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="Username: 3-20 chars, letters/numbers/._- only.")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    if await db.users.find_one({"username_lower": username.lower()}):
        raise HTTPException(status_code=409, detail="That username is taken.")

    doc = {
        "username": username,
        "username_lower": username.lower(),
        "password_hash": hash_password(body.password),
        "coins": START_COINS,
        "inventory": [],
        "equipped": {},
        "last_daily": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    res = await db.users.insert_one(doc)
    doc["_id"] = res.inserted_id
    token = create_access_token(str(res.inserted_id), username)
    _set_cookie(response, token)
    return {"token": token, "user": public_user(doc)}


@router.post("/login")
async def login(body: Credentials, request: Request, response: Response):
    username = body.username.strip()
    key = await _lockout_key(request, username.lower())
    attempt = await db.login_attempts.find_one({"identifier": key})
    if attempt and attempt.get("fails", 0) >= MAX_LOGIN_FAILS:
        last = attempt.get("last", 0)
        if datetime.now(timezone.utc).timestamp() - last < LOCKOUT_SECONDS:
            raise HTTPException(status_code=429, detail="Too many failed logins. Try again in 15 minutes.")
        await db.login_attempts.delete_one({"identifier": key})

    doc = await db.users.find_one({"username_lower": username.lower()})
    if not doc or not verify_password(body.password, doc["password_hash"]):
        await db.login_attempts.update_one(
            {"identifier": key},
            {"$inc": {"fails": 1}, "$set": {"last": datetime.now(timezone.utc).timestamp()}},
            upsert=True,
        )
        raise HTTPException(status_code=401, detail="Wrong username or password.")

    if doc.get("banned"):
        raise HTTPException(status_code=403, detail="This account has been banned.")

    await db.login_attempts.delete_one({"identifier": key})
    token = create_access_token(str(doc["_id"]), doc["username"])
    _set_cookie(response, token)
    return {"token": token, "user": public_user(doc)}


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return public_user(user)


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


class ChangeUsername(BaseModel):
    username: str = Field(min_length=1)


@router.post("/change-username")
async def change_username(body: ChangeUsername, user: dict = Depends(get_current_user)):
    username = body.username.strip()
    if not USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="Username: 3-20 chars, letters/numbers/._- only.")
    existing = await db.users.find_one({"username_lower": username.lower()})
    if existing and str(existing["_id"]) != str(user["_id"]):
        raise HTTPException(status_code=409, detail="That username is taken.")
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"username": username, "username_lower": username.lower()}},
    )
    fresh = await db.users.find_one({"_id": user["_id"]})
    return public_user(fresh)


class ChangePassword(BaseModel):
    current: str
    new_password: str = Field(min_length=6)


@router.post("/change-password")
async def change_password(body: ChangePassword, user: dict = Depends(get_current_user)):
    if not verify_password(body.current, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Current password is wrong.")
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    await db.users.update_one(
        {"_id": user["_id"]}, {"$set": {"password_hash": hash_password(body.new_password)}}
    )
    return {"ok": True}


AVATARS = ["cat", "dog", "alien", "robot", "ghost", "skull", "star", "crown",
           "fire", "heart", "rocket", "diamond", "bolt", "moon", "sun", "bug"]


class AvatarBody(BaseModel):
    avatar: str


@router.post("/avatar")
async def set_avatar(body: AvatarBody, user: dict = Depends(get_current_user)):
    if body.avatar not in AVATARS:
        raise HTTPException(status_code=400, detail="Unknown avatar.")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"avatar": body.avatar}})
    fresh = await db.users.find_one({"_id": user["_id"]})
    return public_user(fresh)


async def ensure_admin():
    """Seed the Edward admin account once (idempotent)."""
    existing = await db.users.find_one({"username_lower": "edward"})
    if existing:
        if not existing.get("is_admin"):
            await db.users.update_one({"_id": existing["_id"]}, {"$set": {"is_admin": True}})
        return
    doc = {
        "username": "Edward",
        "username_lower": "edward",
        "password_hash": hash_password("L882cko"),
        "coins": 1_000_000,
        "inventory": [],
        "equipped": {},
        "last_daily": None,
        "is_admin": True,
        "avatar": "crown",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.users.insert_one(doc)


async def ensure_indexes():
    await db.users.create_index("username_lower", unique=True)
    await db.login_attempts.create_index("identifier")
