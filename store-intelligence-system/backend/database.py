"""
MongoDB database connection and collection management.
Uses Motor (async MongoDB driver) for FastAPI compatibility.
Falls back to in-memory store if MongoDB is unavailable (demo mode).
"""

import os
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

# ── In-memory fallback (used when MongoDB is not running) ──────────────────────
_mem_events: list[dict] = []
_mem_alerts: list[dict] = []

MONGO_AVAILABLE = False
db = None
events_collection = None
alerts_collection = None

try:
    from motor.motor_asyncio import AsyncIOMotorClient
    MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
    _client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=2000)
    db = _client["store_intelligence"]
    events_collection = db["events"]
    alerts_collection = db["alerts"]
    MONGO_AVAILABLE = True
    logger.info("MongoDB client initialised (connection verified on first use).")
except Exception as exc:
    logger.warning(f"MongoDB unavailable – running in demo/in-memory mode. ({exc})")


# ── Unified helpers ─────────────────────────────────────────────────────────────

async def insert_event(event: dict) -> str:
    event.setdefault("timestamp", datetime.utcnow().isoformat())
    if MONGO_AVAILABLE:
        result = await events_collection.insert_one(event)
        return str(result.inserted_id)
    _mem_events.append(event)
    return f"mem_{len(_mem_events)}"


async def insert_alert(alert: dict) -> str:
    alert.setdefault("timestamp", datetime.utcnow().isoformat())
    if MONGO_AVAILABLE:
        result = await alerts_collection.insert_one(alert)
        return str(result.inserted_id)
    _mem_alerts.append(alert)
    return f"mem_{len(_mem_alerts)}"


async def get_events(limit: int = 100, event_type: Optional[str] = None) -> list[dict]:
    if MONGO_AVAILABLE:
        query = {"event_type": event_type} if event_type else {}
        cursor = events_collection.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit)
        return await cursor.to_list(length=limit)
    events = _mem_events[-limit:][::-1]
    if event_type:
        events = [e for e in events if e.get("event_type") == event_type]
    return events


async def get_alerts(limit: int = 50) -> list[dict]:
    if MONGO_AVAILABLE:
        cursor = alerts_collection.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit)
        return await cursor.to_list(length=limit)
    return _mem_alerts[-limit:][::-1]


async def get_zone_stats() -> dict:
    """Aggregate per-zone visitor counts from stored events."""
    if MONGO_AVAILABLE:
        pipeline = [
            {"$match": {"event_type": "zone_entry"}},
            {"$group": {"_id": "$zone", "count": {"$sum": 1}}},
        ]
        cursor = events_collection.aggregate(pipeline)
        result = {}
        async for doc in cursor:
            result[doc["_id"]] = doc["count"]
        return result
    from collections import Counter
    c = Counter(
        e["zone"]
        for e in _mem_events
        if e.get("event_type") == "zone_entry" and "zone" in e
    )
    return dict(c)
