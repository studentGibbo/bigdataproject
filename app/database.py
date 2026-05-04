"""
database.py — MongoDB connection manager.

This module creates ONE connection to MongoDB and reuses it everywhere.
This is called a "singleton" pattern — it avoids opening thousands of
connections accidentally.
"""

import logging
from pymongo import MongoClient
from pymongo.database import Database
from app.config import MONGO_URI, MONGO_DB

logger = logging.getLogger(__name__)

# Module-level variable — only one client is ever created
_client: MongoClient | None = None  # type: ignore[type-arg]


def get_client() -> MongoClient:  # type: ignore[type-arg]
    """Return the shared MongoDB client, creating it if needed."""
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI)
        logger.info("MongoDB client created at %s", MONGO_URI)
    return _client


def get_db() -> Database:  # type: ignore[type-arg]
    """Return the project database."""
    return get_client()[MONGO_DB]


def ping() -> bool:
    """Quick health check — returns True if MongoDB is reachable."""
    try:
        get_client().admin.command("ping")
        return True
    except Exception as e:
        logger.error("MongoDB ping failed: %s", e)
        return False
