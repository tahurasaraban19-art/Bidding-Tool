"""
Mongo connection accessor.

Single source of truth for the database handle so any module (services,
routers) can import ``get_db()`` without circular dependencies on ``server``.
"""
from __future__ import annotations

import os
from motor.motor_asyncio import AsyncIOMotorClient

_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    return _client


def get_db():
    return get_client()[os.environ["DB_NAME"]]


async def close() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
