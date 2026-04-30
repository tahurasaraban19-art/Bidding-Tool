"""
Durable webhook dispatcher.

What this gives you over the previous fire-and-forget code
---------------------------------------------------------
- Every outbound webhook is recorded in ``webhook_deliveries`` before
  the HTTP attempt is made. If the worker dies mid-flight the row remains
  pending and is retried.
- Exponential backoff with jitter: 30s -> 2m -> 10m -> 1h -> 6h -> dead.
- Dead-letter rows are kept for forensic inspection (status = "dead").
- HMAC SHA-256 signature header retained: ``X-BiddingPlatform-Signature``.
- A single background worker drains the queue every ``poll_interval`` seconds.
- Observability endpoint surfaces queue depth, success/failure counts.

Schema of ``webhook_deliveries``
---------------------------------
``id``, ``tenant_id``, ``subscription_id``, ``url``, ``action``, ``payload``,
``body``, ``signature``, ``status`` ("pending"|"delivered"|"failed"|"dead"),
``attempts``, ``next_attempt_at``, ``last_error``, ``last_status_code``,
``created_at``, ``updated_at``, ``delivered_at``.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import random
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx

logger = logging.getLogger("biddingplatform.webhooks")

# Backoff schedule (seconds). Index = attempts already made.
BACKOFF_SCHEDULE = [30, 120, 600, 3600, 21600]
MAX_ATTEMPTS = len(BACKOFF_SCHEDULE) + 1   # +1 for the initial attempt
HTTP_TIMEOUT = 8.0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _next_run_at(attempts_made: int) -> datetime:
    # attempts_made counts how many tries already happened (1 = first failed)
    idx = max(0, min(attempts_made - 1, len(BACKOFF_SCHEDULE) - 1))
    base = BACKOFF_SCHEDULE[idx]
    jitter = random.uniform(0, base * 0.1)
    return _now() + timedelta(seconds=base + jitter)


class WebhookDispatcher:
    """Owns the durable webhook queue and a single background worker."""

    def __init__(self, db, secret: str, poll_interval: float = 10.0) -> None:
        self.db = db
        self.secret = secret.encode()
        self.poll_interval = poll_interval
        self._task: Optional[asyncio.Task] = None
        self._stop = asyncio.Event()

    # ----------------------------------------------------------- enqueue API
    async def enqueue(self, *, tenant_id: str, action: str, payload: dict) -> int:
        """Create one delivery row per active subscription that matches."""
        subs = await self.db.webhook_subscriptions.find(
            {"tenant_id": tenant_id, "active": True}, {"_id": 0},
        ).to_list(200)
        if not subs:
            return 0

        body = json.dumps(
            {"action": action, "payload": payload, "ts": _iso(_now())},
            default=str,
            sort_keys=True,
        )
        signature = hmac.new(self.secret, body.encode(), hashlib.sha256).hexdigest()

        rows = []
        for s in subs:
            if s.get("event_filter") and action not in s["event_filter"]:
                continue
            rows.append({
                "id": str(uuid.uuid4()),
                "tenant_id": tenant_id,
                "subscription_id": s["id"],
                "url": s["url"],
                "action": action,
                "payload": payload,
                "body": body,
                "signature": signature,
                "status": "pending",
                "attempts": 0,
                "next_attempt_at": _iso(_now()),
                "last_error": None,
                "last_status_code": None,
                "created_at": _iso(_now()),
                "updated_at": _iso(_now()),
                "delivered_at": None,
            })
        if rows:
            await self.db.webhook_deliveries.insert_many(rows)
        return len(rows)

    # --------------------------------------------------------- worker control
    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="webhook-dispatcher")
        logger.info("webhook dispatcher started (poll=%ss)", self.poll_interval)

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
        logger.info("webhook dispatcher stopped")

    # ------------------------------------------------------------ worker loop
    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                await self._tick()
            except Exception:
                logger.exception("webhook dispatcher tick failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.poll_interval)
            except asyncio.TimeoutError:
                pass

    async def _tick(self) -> None:
        cutoff = _iso(_now())
        # Process up to 25 due rows per tick
        cursor = self.db.webhook_deliveries.find(
            {"status": "pending", "next_attempt_at": {"$lte": cutoff}},
            {"_id": 0},
        ).limit(25)
        async for row in cursor:
            await self._attempt(row)

    async def _attempt(self, row: dict) -> None:
        attempts = row["attempts"] + 1
        url = row["url"]
        headers = {
            "Content-Type": "application/json",
            "X-BiddingPlatform-Signature": f"sha256={row['signature']}",
            "X-BiddingPlatform-Action": row["action"],
            "X-BiddingPlatform-Delivery": row["id"],
            "X-BiddingPlatform-Attempt": str(attempts),
        }
        ok = False
        status_code: Optional[int] = None
        err: Optional[str] = None
        try:
            async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as c:
                r = await c.post(url, content=row["body"], headers=headers)
                status_code = r.status_code
                ok = 200 <= r.status_code < 300
                if not ok:
                    err = f"http {r.status_code}: {r.text[:200]}"
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"

        if ok:
            await self.db.webhook_deliveries.update_one(
                {"id": row["id"]},
                {"$set": {
                    "status": "delivered",
                    "attempts": attempts,
                    "last_status_code": status_code,
                    "last_error": None,
                    "delivered_at": _iso(_now()),
                    "updated_at": _iso(_now()),
                }},
            )
            return

        # Failed
        if attempts >= MAX_ATTEMPTS:
            await self.db.webhook_deliveries.update_one(
                {"id": row["id"]},
                {"$set": {
                    "status": "dead",
                    "attempts": attempts,
                    "last_status_code": status_code,
                    "last_error": err,
                    "updated_at": _iso(_now()),
                }},
            )
            logger.warning("webhook dead-lettered: %s url=%s err=%s", row["id"], url, err)
            return

        await self.db.webhook_deliveries.update_one(
            {"id": row["id"]},
            {"$set": {
                "attempts": attempts,
                "last_status_code": status_code,
                "last_error": err,
                "next_attempt_at": _iso(_next_run_at(attempts)),
                "updated_at": _iso(_now()),
            }},
        )

    # ----------------------------------------------------- ops / observability
    async def stats(self, tenant_id: Optional[str] = None) -> dict:
        match: dict = {}
        if tenant_id:
            match["tenant_id"] = tenant_id
        pipe = [
            {"$match": match} if match else {"$match": {}},
            {"$group": {"_id": "$status", "count": {"$sum": 1}}},
        ]
        rows = await self.db.webhook_deliveries.aggregate(pipe).to_list(50)
        out = {"pending": 0, "delivered": 0, "failed": 0, "dead": 0}
        for r in rows:
            out[r["_id"]] = r["count"]
        return out
