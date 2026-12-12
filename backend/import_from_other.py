"""One-off importer: pull data from another Emergent project's public API and
load it into this project's MongoDB. Idempotent (skips duplicates)."""
import os
import uuid
import requests
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(Path(__file__).parent / ".env")

BASE = "https://edward-playground.preview.emergentagent.com/api"
GAMES = ["snake", "flappy", "pong", "clicker", "whackamole", "minesweeper", "roulette"]

client = MongoClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]


def fetch(path):
    r = requests.get(f"{BASE}{path}", timeout=30)
    r.raise_for_status()
    return r.json()


def import_wall():
    src = fetch("/wall")
    added = 0
    for e in src:
        # skip the original seeded names (already present locally)
        if e.get("note") == "certified cool \u2605":
            continue
        exists = db.wall.find_one({"name": e["name"], "note": e["note"]})
        if exists:
            continue
        db.wall.insert_one({
            "id": str(uuid.uuid4()),
            "name": e["name"],
            "note": e["note"],
            "og": False,
            "timestamp": e["timestamp"],
        })
        added += 1
    print(f"WALL: imported {added} custom entries")


def import_guestbook():
    src = fetch("/guestbook")
    added = 0
    for e in src:
        exists = db.guestbook.find_one({"name": e["name"], "message": e["message"], "timestamp": e["timestamp"]})
        if exists:
            continue
        db.guestbook.insert_one({
            "id": e.get("id") or str(uuid.uuid4()),
            "name": e["name"],
            "message": e["message"],
            "timestamp": e["timestamp"],
        })
        added += 1
    print(f"GUESTBOOK: imported {added} entries")


def import_scores():
    total = 0
    for g in GAMES:
        src = fetch(f"/scores/{g}")
        added = 0
        for e in src:
            exists = db.scores.find_one({
                "game": g, "handle": e["handle"], "score": e["score"], "timestamp": e["timestamp"]
            })
            if exists:
                continue
            db.scores.insert_one({
                "game": g,
                "handle": e["handle"],
                "user_id": None,
                "score": e["score"],
                "timestamp": e["timestamp"],
            })
            added += 1
        total += added
        print(f"SCORES[{g}]: imported {added}")
    print(f"SCORES: total imported {total}")


if __name__ == "__main__":
    import_wall()
    import_guestbook()
    import_scores()
    print("DONE")
