from dotenv import load_dotenv
from pathlib import Path
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os
import logging
import uuid
import jwt
import bcrypt
import hashlib
import hmac
import json as _json
import secrets
import asyncio
import httpx
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal, Set, Dict

from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, status, UploadFile, File, WebSocket, WebSocketDisconnect
from starlette.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse, Response as FastResponse
from fastapi.staticfiles import StaticFiles
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, ConfigDict

# Service layer
from services.email_service import EmailService, render_otp_email
from services.storage_service import StorageService
from services.webhook_dispatcher import WebhookDispatcher

# ---------- Setup ----------
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

JWT_SECRET = os.environ['JWT_SECRET']
JWT_ALGO = "HS256"

app = FastAPI(title="Bidding Platform V3 API")
api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("biddingplatform")
# ---------- Helpers ----------
def now_utc() -> datetime:
    return datetime.now(timezone.utc)

def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()

def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False

def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id, "email": email, "role": role,
        "exp": now_utc() + timedelta(hours=12), "type": "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)

def serialize_doc(doc):
    if not doc:
        return doc
    if isinstance(doc, list):
        return [serialize_doc(d) for d in doc]
    if isinstance(doc, dict):
        d = {k: v for k, v in doc.items() if k != "_id"}
        d.pop("password_hash", None)
        return d
    return doc

ROLES_BUYER = {"buyer_admin", "buyer_creator", "buyer_reviewer", "buyer_approver", "buyer_observer"}
ROLES_SUPPLIER = {"supplier_admin", "supplier_bidder"}

# ---------- Models ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str
    role: Literal["buyer_admin", "supplier_admin"]
    company_name: str
    # supplier extras
    categories: Optional[List[str]] = None
    service_areas: Optional[List[str]] = None

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str
    tenant_id: Optional[str] = None
    supplier_company_id: Optional[str] = None
    company_name: Optional[str] = None

class LotIn(BaseModel):
    name: str
    description: Optional[str] = ""
    quantity: float = 1
    uom: str = "unit"
    starting_price: float
    reserve_price: Optional[float] = None

class EventCreateIn(BaseModel):
    title: str
    description: Optional[str] = ""
    auction_type: Literal["reverse", "forward"] = "reverse"
    currency: str = "USD"
    bid_increment_type: Literal["fixed", "percentage", "none"] = "fixed"
    bid_increment_value: float = 1.0
    tie_breaker: Literal["earliest", "lead_time", "none"] = "earliest"
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: Optional[int] = 60
    # Anti-snipe / dynamic extension
    extension_enabled: bool = False
    extension_trigger_seconds: int = 60   # bid within last X seconds triggers
    extension_seconds: int = 60           # extends end time by X seconds
    # Multi-attribute scoring criteria. If criteria_enabled=true, award uses
    # weighted score across price/lead_time/quality. Weights must sum ~1.0.
    criteria_enabled: bool = False
    weight_price: float = 1.0
    weight_lead_time: float = 0.0
    weight_quality: float = 0.0
    lots: List[LotIn]
    invited_supplier_company_ids: List[str] = []

class EventUpdateIn(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    auction_type: Optional[Literal["reverse", "forward"]] = None
    bid_increment_type: Optional[Literal["fixed", "percentage", "none"]] = None
    bid_increment_value: Optional[float] = None
    tie_breaker: Optional[Literal["earliest", "lead_time", "none"]] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    extension_enabled: Optional[bool] = None
    extension_trigger_seconds: Optional[int] = None
    extension_seconds: Optional[int] = None
    lots: Optional[List[LotIn]] = None
    invited_supplier_company_ids: Optional[List[str]] = None

class BidIn(BaseModel):
    lot_id: str
    amount: float
    lead_time_days: Optional[int] = None
    quality_score: Optional[float] = None  # 0-100, used in multi-attribute scoring

class SupplierUpdateIn(BaseModel):
    company_name: Optional[str] = None
    categories: Optional[List[str]] = None
    service_areas: Optional[List[str]] = None
    description: Optional[str] = None

class SupplierStatusIn(BaseModel):
    status: Literal["pending", "approved", "rejected"]
    reason: Optional[str] = None

class OverrideProposeIn(BaseModel):
    lot_id: str
    proposed_winner_supplier_company_id: str
    reason: str = Field(min_length=10)

    @classmethod
    def __get_validators__(cls):
        # Pydantic v2 uses model validators; whitespace trim handled in endpoint.
        yield from super().__get_validators__() if hasattr(super(), "__get_validators__") else []

class OverrideDecideIn(BaseModel):
    lot_id: str
    decision: Literal["approved", "rejected"]
    note: Optional[str] = ""

# ---------- Auth dependencies ----------
async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
        if payload.get("type") != "access":
            raise HTTPException(401, "Invalid token")
        user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0})
        if not user:
            raise HTTPException(401, "User not found")
        user.pop("password_hash", None)
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")

def require_role(*roles):
    async def dep(user: dict = Depends(get_current_user)):
        if user["role"] not in roles and user["role"] != "platform_admin":
            raise HTTPException(403, f"Requires role: {roles}")
        return user
    return dep

def require_buyer():
    async def dep(user: dict = Depends(get_current_user)):
        if user["role"] not in ROLES_BUYER and user["role"] != "platform_admin":
            raise HTTPException(403, "Buyer role required")
        return user
    return dep

def require_supplier():
    async def dep(user: dict = Depends(get_current_user)):
        if user["role"] not in ROLES_SUPPLIER:
            raise HTTPException(403, "Supplier role required")
        return user
    return dep

# ---------- WebSocket Connection Manager ----------
class WSManager:
    def __init__(self):
        self.rooms: Dict[str, Set[WebSocket]] = {}
    async def connect(self, room: str, ws: WebSocket):
        await ws.accept()
        self.rooms.setdefault(room, set()).add(ws)
    def disconnect(self, room: str, ws: WebSocket):
        self.rooms.get(room, set()).discard(ws)
    async def broadcast(self, room: str, message: dict):
        dead = []
        for ws in list(self.rooms.get(room, set())):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(room, ws)

ws_manager = WSManager()

# ---------- Service layer (email / storage / webhooks) ----------
email_service = EmailService(db)
storage_service = StorageService()
webhook_dispatcher = WebhookDispatcher(
    db=db,
    secret=os.environ.get("WEBHOOK_SECRET", "change-me"),
    poll_interval=float(os.environ.get("WEBHOOK_POLL_INTERVAL", "10")),
)

# ---------- Outbound Webhooks ----------
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "change-me")

async def _fire_webhooks(tenant_id: str, action: str, payload: dict):
    """Durable enqueue — actual HTTP delivery is handled by WebhookDispatcher."""
    try:
        await webhook_dispatcher.enqueue(tenant_id=tenant_id, action=action, payload=payload)
    except Exception as e:
        logger.warning(f"webhook enqueue failed action={action}: {e}")

# ---------- Bid Velocity / Anti-gaming ----------
async def _record_bid_event(*, supplier_id: str, event_id: str, ip: str):
    await db.bid_events.insert_one({
        "supplier_company_id": supplier_id,
        "event_id": event_id,
        "ip": ip,
        "ts": now_utc(),
    })

async def _check_bid_velocity(supplier_id: str, event_id: str) -> None:
    cutoff = now_utc() - timedelta(seconds=10)
    count = await db.bid_events.count_documents({
        "supplier_company_id": supplier_id, "event_id": event_id, "ts": {"$gte": cutoff},
    })
    if count >= 8:  # >= 8 bids in last 10s
        raise HTTPException(429, "Bid velocity limit exceeded — slow down")

async def audit(actor: dict, action: str, entity_type: str, entity_id: str, payload: dict = None):
    # Resolve tenant_id from the entity when possible so cross-actor events
    # (supplier-triggered extension, admin-decided override) remain visible to
    # the owning buyer tenant's audit log.
    tenant_id = actor.get("tenant_id")
    if entity_type == "event" and entity_id:
        ev = await db.events.find_one({"id": entity_id}, {"_id": 0, "tenant_id": 1})
        if ev and ev.get("tenant_id"):
            tenant_id = ev["tenant_id"]
    # Tamper-evident: chain SHA-256(prev_hash + canonical_doc) per audit log
    prev = await db.audit_logs.find({}, {"_id": 0, "hash": 1}).sort("created_at", -1).limit(1).to_list(1)
    prev_hash = prev[0]["hash"] if prev and prev[0].get("hash") else "0" * 64
    log_id = str(uuid.uuid4())
    created_at = iso(now_utc())
    canonical = _json.dumps({
        "id": log_id, "tenant_id": tenant_id, "actor_id": actor["id"],
        "actor_email": actor["email"], "action": action,
        "entity_type": entity_type, "entity_id": entity_id,
        "payload": payload or {}, "created_at": created_at, "prev_hash": prev_hash,
    }, sort_keys=True, default=str)
    h = hashlib.sha256(canonical.encode()).hexdigest()
    log = {
        "id": log_id, "tenant_id": tenant_id,
        "actor_id": actor["id"], "actor_email": actor["email"],
        "action": action, "entity_type": entity_type, "entity_id": entity_id,
        "payload": payload or {}, "created_at": created_at,
        "prev_hash": prev_hash, "hash": h,
    }
    await db.audit_logs.insert_one(log)
    # Fire outbound webhooks (best-effort, non-blocking)
    if tenant_id:
        asyncio.create_task(_fire_webhooks(tenant_id, action, {
            "action": action, "entity_type": entity_type, "entity_id": entity_id,
            "payload": payload or {}, "actor_email": actor["email"], "created_at": created_at,
        }))

def set_auth_cookie(resp: Response, token: str):
    resp.set_cookie(
        key="access_token", value=token, httponly=True,
        secure=True, samesite="none", max_age=12 * 3600, path="/",
    )

# ---------- Auth Endpoints ----------
@api.post("/auth/register")
async def register(body: RegisterIn, response: Response):
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "Email already registered")

    user_id = str(uuid.uuid4())
    user_doc = {
        "id": user_id,
        "email": email,
        "password_hash": hash_password(body.password),
        "name": body.name,
        "role": body.role,
        "company_name": body.company_name,
        "created_at": iso(now_utc()),
    }

    if body.role == "buyer_admin":
        tenant_id = str(uuid.uuid4())
        await db.tenants.insert_one({
            "id": tenant_id,
            "name": body.company_name,
            "created_at": iso(now_utc()),
        })
        user_doc["tenant_id"] = tenant_id
    else:  # supplier_admin
        sc_id = str(uuid.uuid4())
        await db.supplier_companies.insert_one({
            "id": sc_id,
            "name": body.company_name,
            "categories": body.categories or [],
            "service_areas": body.service_areas or [],
            "status": "pending",
            "description": "",
            "created_at": iso(now_utc()),
        })
        user_doc["supplier_company_id"] = sc_id

    await db.users.insert_one(user_doc)
    token = create_access_token(user_id, email, body.role)
    set_auth_cookie(response, token)
    user_doc.pop("password_hash", None)
    user_doc.pop("_id", None)
    return {"user": user_doc, "access_token": token}

@api.post("/auth/login")
async def login(body: LoginIn, response: Response):
    email = body.email.lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    token = create_access_token(user["id"], email, user["role"])
    set_auth_cookie(response, token)
    return {"user": serialize_doc(user), "access_token": token}

@api.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}

@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user

# ---------- Suppliers ----------
@api.get("/suppliers")
async def list_suppliers(user: dict = Depends(get_current_user)):
    docs = await db.supplier_companies.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs

@api.get("/suppliers/me")
async def my_supplier(user: dict = Depends(require_supplier())):
    sc = await db.supplier_companies.find_one({"id": user["supplier_company_id"]}, {"_id": 0})
    if not sc:
        raise HTTPException(404, "Supplier company not found")
    return sc

@api.patch("/suppliers/me")
async def update_my_supplier(body: SupplierUpdateIn, user: dict = Depends(require_supplier())):
    update = {k: v for k, v in body.model_dump(exclude_none=True).items()}
    if not update:
        return await db.supplier_companies.find_one({"id": user["supplier_company_id"]}, {"_id": 0})
    if "company_name" in update:
        update["name"] = update.pop("company_name")
    await db.supplier_companies.update_one({"id": user["supplier_company_id"]}, {"$set": update})
    await audit(user, "supplier.update", "supplier_company", user["supplier_company_id"], update)
    return await db.supplier_companies.find_one({"id": user["supplier_company_id"]}, {"_id": 0})

@api.post("/suppliers/{supplier_id}/status")
async def set_supplier_status(supplier_id: str, body: SupplierStatusIn, user: dict = Depends(get_current_user)):
    if user["role"] not in ("platform_admin", "buyer_admin", "buyer_approver"):
        raise HTTPException(403, "Not authorized")
    sc = await db.supplier_companies.find_one({"id": supplier_id})
    if not sc:
        raise HTTPException(404, "Supplier not found")
    await db.supplier_companies.update_one({"id": supplier_id}, {"$set": {"status": body.status}})
    await audit(user, f"supplier.{body.status}", "supplier_company", supplier_id, {"reason": body.reason})
    return await db.supplier_companies.find_one({"id": supplier_id}, {"_id": 0})

# ---------- Events ----------
def _build_lots(lots: List[LotIn]) -> List[dict]:
    return [{
        "id": str(uuid.uuid4()),
        "name": lt.name, "description": lt.description or "",
        "quantity": lt.quantity, "uom": lt.uom,
        "starting_price": lt.starting_price,
        "reserve_price": lt.reserve_price,
        "current_best": None,
    } for lt in lots]

@api.post("/events")
async def create_event(body: EventCreateIn, user: dict = Depends(require_buyer())):
    eid = str(uuid.uuid4())
    starts = body.starts_at or now_utc()
    ends = body.ends_at or (starts + timedelta(minutes=body.duration_minutes or 60))
    doc = {
        "id": eid,
        "tenant_id": user.get("tenant_id"),
        "title": body.title,
        "description": body.description,
        "auction_type": body.auction_type,
        "currency": body.currency,
        "bid_increment_type": body.bid_increment_type,
        "bid_increment_value": body.bid_increment_value,
        "tie_breaker": body.tie_breaker,
        "starts_at": iso(starts),
        "ends_at": iso(ends),
        "duration_minutes": body.duration_minutes,
        "extension_enabled": body.extension_enabled,
        "extension_trigger_seconds": body.extension_trigger_seconds,
        "extension_seconds": body.extension_seconds,
        "extensions_count": 0,
        "criteria_enabled": body.criteria_enabled,
        "weight_price": body.weight_price,
        "weight_lead_time": body.weight_lead_time,
        "weight_quality": body.weight_quality,
        "lots": _build_lots(body.lots),
        "invited_supplier_company_ids": body.invited_supplier_company_ids or [],
        "status": "draft",
        "created_by": user["id"],
        "created_by_name": user["name"],
        "created_at": iso(now_utc()),
        "submitted_at": None, "approved_at": None, "launched_at": None,
        "closed_at": None, "awarded_at": None,
        "award": None,
    }
    await db.events.insert_one(doc)
    await audit(user, "event.create", "event", eid, {"title": body.title})
    return serialize_doc(doc)

@api.get("/events")
async def list_events(user: dict = Depends(get_current_user)):
    q = {}
    if user["role"] in ROLES_BUYER:
        q = {"tenant_id": user.get("tenant_id")}
    elif user["role"] in ROLES_SUPPLIER:
        q = {
            "invited_supplier_company_ids": user["supplier_company_id"],
            "status": {"$in": ["live", "closed", "awarded"]},
        }
    docs = await db.events.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs

@api.get("/events/{event_id}")
async def get_event(event_id: str, user: dict = Depends(get_current_user)):
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404, "Event not found")
    # supplier visibility
    if user["role"] in ROLES_SUPPLIER:
        if user["supplier_company_id"] not in ev.get("invited_supplier_company_ids", []):
            raise HTTPException(403, "Not invited")
        if ev["status"] in ("draft", "submitted", "approved"):
            raise HTTPException(403, "Event not yet live")
    return ev

@api.patch("/events/{event_id}")
async def update_event(event_id: str, body: EventUpdateIn, user: dict = Depends(require_buyer())):
    ev = await db.events.find_one({"id": event_id})
    if not ev:
        raise HTTPException(404)
    if ev["status"] != "draft":
        raise HTTPException(400, "Only draft events are editable")
    update = body.model_dump(exclude_none=True)
    if "lots" in update:
        update["lots"] = _build_lots([LotIn(**lt) for lt in update["lots"]])
    if "starts_at" in update and isinstance(update["starts_at"], datetime):
        update["starts_at"] = iso(update["starts_at"])
    if "ends_at" in update and isinstance(update["ends_at"], datetime):
        update["ends_at"] = iso(update["ends_at"])
    await db.events.update_one({"id": event_id}, {"$set": update})
    await audit(user, "event.update", "event", event_id, update)
    return await db.events.find_one({"id": event_id}, {"_id": 0})

async def _transition_event(event_id: str, user: dict, from_statuses: list, to_status: str, extra_set: dict = None):
    ev = await db.events.find_one({"id": event_id})
    if not ev:
        raise HTTPException(404)
    if ev["status"] not in from_statuses:
        raise HTTPException(400, f"Cannot transition from {ev['status']} to {to_status}")
    update = {"status": to_status}
    if extra_set:
        update.update(extra_set)
    await db.events.update_one({"id": event_id}, {"$set": update})
    await audit(user, f"event.{to_status}", "event", event_id, {})
    return await db.events.find_one({"id": event_id}, {"_id": 0})

@api.post("/events/{event_id}/submit")
async def submit_event(event_id: str, user: dict = Depends(require_buyer())):
    return await _transition_event(event_id, user, ["draft"], "submitted", {"submitted_at": iso(now_utc())})

@api.post("/events/{event_id}/approve")
async def approve_event(event_id: str, user: dict = Depends(get_current_user)):
    if user["role"] not in ("buyer_approver", "buyer_admin", "platform_admin"):
        raise HTTPException(403, "Approver role required")
    ev = await db.events.find_one({"id": event_id})
    if ev and ev.get("created_by") == user["id"] and user["role"] != "platform_admin":
        raise HTTPException(403, "Segregation of duties: cannot approve own event")
    return await _transition_event(event_id, user, ["submitted"], "approved", {"approved_at": iso(now_utc()), "approved_by": user["id"]})

@api.post("/events/{event_id}/launch")
async def launch_event(event_id: str, user: dict = Depends(require_buyer())):
    return await _transition_event(event_id, user, ["approved"], "live", {"launched_at": iso(now_utc())})

@api.post("/events/{event_id}/close")
async def close_event(event_id: str, user: dict = Depends(require_buyer())):
    return await _transition_event(event_id, user, ["live"], "closed", {"closed_at": iso(now_utc())})

def _bid_score(bid: dict, ev: dict, *, ref_price: float, ref_lead: float) -> float:
    """Composite score (higher=better). Used only when criteria_enabled."""
    forward = _is_forward(ev)
    # price component: for reverse, lower price better; for forward, higher better.
    p = (ref_price - bid["amount"]) / ref_price if ref_price else 0
    if forward:
        p = (bid["amount"] - ref_price) / ref_price if ref_price else 0
    lt = 0.0
    if ref_lead and bid.get("lead_time_days") is not None:
        lt = (ref_lead - bid["lead_time_days"]) / ref_lead
    q = (bid.get("quality_score") or 0) / 100.0
    return (
        ev.get("weight_price", 1.0) * p
        + ev.get("weight_lead_time", 0.0) * lt
        + ev.get("weight_quality", 0.0) * q
    )

def _pick_winner(bids: list, ev: dict) -> dict:
    if not bids:
        return None
    if not ev.get("criteria_enabled"):
        # legacy logic: lowest for reverse, highest for forward
        forward = _is_forward(ev)
        return sorted(bids, key=lambda b: (-b["amount"] if forward else b["amount"], b["created_at"]))[0]
    ref_price = max(b["amount"] for b in bids) or 1
    leads = [b["lead_time_days"] for b in bids if b.get("lead_time_days") is not None]
    ref_lead = max(leads) if leads else 0
    return max(bids, key=lambda b: _bid_score(b, ev, ref_price=ref_price, ref_lead=ref_lead))

@api.post("/events/{event_id}/award")
async def award_event(event_id: str, user: dict = Depends(get_current_user)):
    if user["role"] not in ("buyer_approver", "buyer_admin", "platform_admin"):
        raise HTTPException(403, "Approver role required")
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404)
    if ev["status"] != "closed":
        raise HTTPException(400, "Event must be closed before award")

    award = {"lots": [], "decided_by": user["id"], "decided_at": iso(now_utc()),
             "criteria_enabled": bool(ev.get("criteria_enabled"))}
    for lot in ev["lots"]:
        bids = await db.bids.find(
            {"event_id": event_id, "lot_id": lot["id"]}, {"_id": 0}
        ).to_list(500)
        winner = _pick_winner(bids, ev)
        award["lots"].append({
            "lot_id": lot["id"],
            "lot_name": lot["name"],
            "winner_supplier_company_id": winner["supplier_company_id"] if winner else None,
            "winning_amount": winner["amount"] if winner else None,
            "winning_bid_id": winner["id"] if winner else None,
            "total_bids": len(bids),
            "auto_winner_supplier_company_id": winner["supplier_company_id"] if winner else None,
            "auto_winner_amount": winner["amount"] if winner else None,
            "override": None,
        })
    await db.events.update_one({"id": event_id}, {"$set": {"status": "awarded", "awarded_at": iso(now_utc()), "award": award}})
    await audit(user, "event.awarded", "event", event_id, {"lots": len(award["lots"]), "auction_type": ev.get("auction_type")})
    await ws_manager.broadcast(f"event:{event_id}", {"type": "awarded"})
    return await db.events.find_one({"id": event_id}, {"_id": 0})

# ---------- Override Governance ----------
def _validate_override_proposal_basics(ev: dict, lot_id: str, reason: str):
    """Returns (lot_award, reason_clean) or raises."""
    if ev.get("status") != "awarded":
        raise HTTPException(400, "Override can only be proposed on an awarded event")
    reason_clean = (reason or "").strip()
    if len(reason_clean) < 10:
        raise HTTPException(422, "Reason must be at least 10 non-whitespace characters")
    award = ev.get("award") or {}
    lot_award = next((la for la in award.get("lots", []) if la["lot_id"] == lot_id), None)
    if not lot_award:
        raise HTTPException(404, "Lot award not found")
    if lot_award.get("override") and lot_award["override"].get("decision") == "approved":
        raise HTTPException(400, "An approved override already exists for this lot")
    return lot_award, reason_clean

def _build_override_doc(*, lot_award: dict, proposed_supplier_id: str, proposed_bid: dict,
                        reason: str, user: dict) -> dict:
    auto_amt = lot_award.get("auto_winner_amount") or 0
    delta = proposed_bid["amount"] - auto_amt
    delta_pct = (delta / auto_amt * 100.0) if auto_amt else None
    return {
        "id": str(uuid.uuid4()),
        "proposed_winner_supplier_company_id": proposed_supplier_id,
        "proposed_amount": proposed_bid["amount"],
        "proposed_bid_id": proposed_bid["id"],
        "reason": reason,
        "proposed_by": user["id"],
        "proposed_by_name": user["name"],
        "proposed_at": iso(now_utc()),
        "decision": "pending",
        "variance_amount": delta,
        "variance_pct": delta_pct,
    }

@api.post("/events/{event_id}/override/propose")
async def propose_override(event_id: str, body: OverrideProposeIn, user: dict = Depends(require_buyer())):
    """Award Committee proposes overriding the auto-winner with reason."""
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404)
    lot_award, reason_clean = _validate_override_proposal_basics(ev, body.lot_id, body.reason)

    proposed = body.proposed_winner_supplier_company_id
    bid = await db.bids.find_one(
        {"event_id": event_id, "lot_id": body.lot_id, "supplier_company_id": proposed},
        {"_id": 0},
    )
    if not bid:
        raise HTTPException(400, "Proposed supplier has no bid for this lot")

    override = _build_override_doc(
        lot_award=lot_award, proposed_supplier_id=proposed,
        proposed_bid=bid, reason=reason_clean, user=user,
    )
    await db.events.update_one(
        {"id": event_id, "award.lots.lot_id": body.lot_id},
        {"$set": {"award.lots.$.override": override}},
    )
    await audit(user, "override.proposed", "event", event_id, {"lot_id": body.lot_id, "reason": reason_clean})
    return await db.events.find_one({"id": event_id}, {"_id": 0})

@api.post("/events/{event_id}/override/decide")
async def decide_override(event_id: str, body: OverrideDecideIn, user: dict = Depends(get_current_user)):
    """Independent Approver approves/rejects override — must NOT be the proposer."""
    if user["role"] not in ("buyer_approver", "buyer_admin", "platform_admin"):
        raise HTTPException(403, "Approver role required")
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404)
    award = ev.get("award") or {}
    lot_award = next((la for la in award.get("lots", []) if la["lot_id"] == body.lot_id), None)
    if not lot_award or not lot_award.get("override"):
        raise HTTPException(404, "No pending override for this lot")
    ov = lot_award["override"]
    if ov.get("decision") != "pending":
        raise HTTPException(400, "Override already decided")
    if ov["proposed_by"] == user["id"] and user["role"] != "platform_admin":
        raise HTTPException(403, "Segregation of duties: proposer cannot decide their own override")

    ov["decision"] = body.decision
    ov["decided_by"] = user["id"]
    ov["decided_by_name"] = user["name"]
    ov["decided_at"] = iso(now_utc())
    ov["note"] = body.note or ""

    set_doc = {"award.lots.$.override": ov}
    if body.decision == "approved":
        set_doc["award.lots.$.winner_supplier_company_id"] = ov["proposed_winner_supplier_company_id"]
        set_doc["award.lots.$.winning_amount"] = ov["proposed_amount"]
        set_doc["award.lots.$.winning_bid_id"] = ov["proposed_bid_id"]
    await db.events.update_one(
        {"id": event_id, "award.lots.lot_id": body.lot_id},
        {"$set": set_doc},
    )
    await audit(user, f"override.{body.decision}", "event", event_id, {"lot_id": body.lot_id, "note": body.note})
    return await db.events.find_one({"id": event_id}, {"_id": 0})

# ---------- Bid logic helpers ----------
def _is_forward(ev: dict) -> bool:
    return ev.get("auction_type") == "forward"

def _calc_min_step(best_amount: float, inc_type: str, inc_val: float) -> float:
    """Minimum required improvement step (positive number)."""
    if inc_type == "fixed":
        return inc_val
    if inc_type == "percentage":
        return best_amount * (inc_val / 100.0)
    return 0.0

async def _current_best_amount(event_id: str, lot_id: str, fallback: float, *, forward: bool) -> float:
    """Current best is lowest for reverse, highest for forward."""
    direction = -1 if forward else 1  # sort: 1=asc, -1=desc
    best = await db.bids.find(
        {"event_id": event_id, "lot_id": lot_id}, {"_id": 0}
    ).sort("amount", direction).limit(1).to_list(1)
    return best[0]["amount"] if best else fallback

def _validate_bid_amount(amount: float, best: float, min_step: float, *, forward: bool) -> None:
    if amount <= 0:
        raise HTTPException(400, "Amount must be positive")
    if forward:
        required_min = best + min_step
        if amount < required_min:
            raise HTTPException(
                400,
                f"Bid must be ≥ {required_min:.2f} (current best {best:.2f}, min increment {min_step:.2f})",
            )
    else:
        required_max = best - min_step
        if amount > required_max:
            raise HTTPException(
                400,
                f"Bid must be ≤ {required_max:.2f} (current best {best:.2f}, min decrement {min_step:.2f})",
            )

# Backwards-compat alias used by older tests:
def _calc_min_decrement(best_amount: float, inc_type: str, inc_val: float) -> float:
    return _calc_min_step(best_amount, inc_type, inc_val)

async def _maybe_extend_event(ev: dict) -> Optional[str]:
    """If anti-snipe is enabled and a bid arrives within trigger window, extend ends_at.
    Returns the new ends_at ISO string if extended, else None."""
    if not ev.get("extension_enabled"):
        return None
    ends_at = datetime.fromisoformat(ev["ends_at"])
    secs_left = (ends_at - now_utc()).total_seconds()
    if secs_left > ev.get("extension_trigger_seconds", 60):
        return None
    new_ends = ends_at + timedelta(seconds=ev.get("extension_seconds", 60))
    new_iso = iso(new_ends)
    await db.events.update_one(
        {"id": ev["id"]},
        {"$set": {"ends_at": new_iso}, "$inc": {"extensions_count": 1}},
    )
    return new_iso

# ---------- Bids ----------
@api.post("/events/{event_id}/bids")
async def place_bid(event_id: str, body: BidIn, request: Request, user: dict = Depends(require_supplier())):
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404, "Event not found")
    if ev["status"] != "live":
        raise HTTPException(400, "Event is not live")
    if user["supplier_company_id"] not in ev.get("invited_supplier_company_ids", []):
        raise HTTPException(403, "You are not invited to this event")
    if now_utc() > datetime.fromisoformat(ev["ends_at"]):
        raise HTTPException(400, "Event has ended")

    # Anti-gaming: rate-limit bids per supplier per event
    await _check_bid_velocity(user["supplier_company_id"], event_id)

    lot = next((lt for lt in ev["lots"] if lt["id"] == body.lot_id), None)
    if not lot:
        raise HTTPException(400, "Invalid lot")

    forward = _is_forward(ev)
    best_amt = await _current_best_amount(event_id, body.lot_id, lot["starting_price"], forward=forward)
    min_step = _calc_min_step(best_amt, ev["bid_increment_type"], ev["bid_increment_value"])
    _validate_bid_amount(body.amount, best_amt, min_step, forward=forward)

    client_ip = request.client.host if request.client else "unknown"
    bid_id = str(uuid.uuid4())
    bid_doc = {
        "id": bid_id,
        "event_id": event_id,
        "lot_id": body.lot_id,
        "supplier_company_id": user["supplier_company_id"],
        "supplier_user_id": user["id"],
        "amount": body.amount,
        "lead_time_days": body.lead_time_days,
        "quality_score": body.quality_score,
        "client_ip": client_ip,
        "created_at": iso(now_utc()),
    }
    await db.bids.insert_one(bid_doc)
    await _record_bid_event(supplier_id=user["supplier_company_id"], event_id=event_id, ip=client_ip)

    new_best = await _current_best_amount(event_id, body.lot_id, lot["starting_price"], forward=forward)
    await db.events.update_one(
        {"id": event_id, "lots.id": body.lot_id},
        {"$set": {"lots.$.current_best": new_best}},
    )
    extended_to = await _maybe_extend_event(ev)
    if extended_to:
        await audit(user, "event.extended", "event", event_id, {"new_ends_at": extended_to})
        await ws_manager.broadcast(f"event:{event_id}", {"type": "extended", "ends_at": extended_to})
    await audit(user, "bid.place", "bid", bid_id, {"event_id": event_id, "lot_id": body.lot_id, "amount": body.amount})
    await ws_manager.broadcast(f"event:{event_id}", {
        "type": "bid", "lot_id": body.lot_id, "amount": body.amount, "supplier_label": f"S-{user['supplier_company_id'][:6].upper()}",
    })
    return serialize_doc(bid_doc)

def _bid_entry_for_buyer(b: dict, ev_status: str, suppliers_map: dict) -> dict:
    """Buyer view: masked during live, revealed after close/award."""
    base = {"amount": b["amount"], "lead_time_days": b.get("lead_time_days"),
            "created_at": b["created_at"], "bid_id": b["id"]}
    if ev_status == "live":
        base["supplier_label"] = f"S-{b['supplier_company_id'][:6].upper()}"
    else:
        base["supplier_label"] = suppliers_map.get(
            b["supplier_company_id"], f"S-{b['supplier_company_id'][:6].upper()}"
        )
        base["supplier_company_id"] = b["supplier_company_id"]
    return base

def _bid_entry_for_supplier(b: dict, my_supplier_id: Optional[str]) -> dict:
    base = {"amount": b["amount"], "lead_time_days": b.get("lead_time_days"),
            "created_at": b["created_at"], "bid_id": b["id"]}
    if b["supplier_company_id"] == my_supplier_id:
        base["supplier_label"] = "You"
        base["mine"] = True
    else:
        base["supplier_label"] = f"S-{b['supplier_company_id'][:6].upper()}"
    return base

def _build_lot_leaderboard(lot: dict, lot_bids: list, *, is_buyer: bool,
                           ev_status: str, my_supplier_id: Optional[str],
                           suppliers_map: dict) -> dict:
    leaderboard = []
    for idx, b in enumerate(lot_bids):
        entry = (_bid_entry_for_buyer(b, ev_status, suppliers_map)
                 if is_buyer else _bid_entry_for_supplier(b, my_supplier_id))
        entry["rank"] = idx + 1
        leaderboard.append(entry)
    return {
        "lot_id": lot["id"], "lot_name": lot["name"],
        "starting_price": lot["starting_price"],
        "current_best": lot.get("current_best"),
        "total_bids": len(lot_bids),
        "leaderboard": leaderboard,
    }

@api.get("/events/{event_id}/bids")
async def get_event_bids(event_id: str, user: dict = Depends(get_current_user)):
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404)
    bids = await db.bids.find({"event_id": event_id}, {"_id": 0}) \
        .sort([("amount", 1), ("created_at", 1)]).to_list(2000)

    is_buyer = user["role"] in ROLES_BUYER or user["role"] == "platform_admin"
    reveal_after_close = ev["status"] in ("closed", "awarded")
    suppliers_map = {}
    if is_buyer and reveal_after_close:
        sc_ids = list({b["supplier_company_id"] for b in bids})
        if sc_ids:
            scs = await db.supplier_companies.find({"id": {"$in": sc_ids}}, {"_id": 0}).to_list(500)
            suppliers_map = {s["id"]: s["name"] for s in scs}

    lots_view = [
        _build_lot_leaderboard(
            lot,
            [b for b in bids if b["lot_id"] == lot["id"]],
            is_buyer=is_buyer,
            ev_status=ev["status"],
            my_supplier_id=user.get("supplier_company_id"),
            suppliers_map=suppliers_map,
        )
        for lot in ev["lots"]
    ]
    return {"event_id": event_id, "status": ev["status"], "lots": lots_view}

# ---------- Savings Analytics ----------
def _quarter_of(dt: datetime) -> str:
    q = (dt.month - 1) // 3 + 1
    return f"{dt.year}-Q{q}"

def _compute_event_savings(ev: dict) -> dict:
    """For a single awarded event, compute baseline vs final per-lot and total."""
    forward = ev.get("auction_type") == "forward"
    award = ev.get("award") or {}
    rows = []
    total_baseline = 0.0
    total_final = 0.0
    for lot in ev.get("lots", []):
        qty = lot.get("quantity") or 1
        baseline = (lot.get("starting_price") or 0) * qty
        la = next((x for x in award.get("lots", []) if x["lot_id"] == lot["id"]), None)
        amt = (la or {}).get("winning_amount")
        final = (amt or 0) * qty
        total_baseline += baseline
        total_final += final
        rows.append({
            "lot_id": lot["id"],
            "lot_name": lot["name"],
            "quantity": qty,
            "uom": lot.get("uom"),
            "starting_price": lot.get("starting_price"),
            "winning_amount": amt,
            "baseline_total": baseline,
            "final_total": final,
        })
    if forward:
        savings = total_final - total_baseline   # uplift
        kind = "uplift"
    else:
        savings = total_baseline - total_final
        kind = "savings"
    pct = (savings / total_baseline * 100.0) if total_baseline else 0.0
    return {
        "event_id": ev["id"],
        "title": ev.get("title"),
        "auction_type": ev.get("auction_type"),
        "currency": ev.get("currency", "USD"),
        "awarded_at": ev.get("awarded_at"),
        "quarter": _quarter_of(datetime.fromisoformat(ev["awarded_at"])) if ev.get("awarded_at") else None,
        "baseline_total": round(total_baseline, 2),
        "final_total": round(total_final, 2),
        "savings": round(savings, 2),
        "savings_pct": round(pct, 2),
        "kind": kind,
        "lots": rows,
    }

def _empty_type_buckets() -> dict:
    return {
        "reverse": {"baseline": 0, "final": 0, "savings": 0, "events": 0},
        "forward": {"baseline": 0, "final": 0, "savings": 0, "events": 0},
    }

def _accumulate_savings_buckets(by_event: list) -> tuple:
    by_quarter: dict = {}
    type_totals = _empty_type_buckets()
    for r in by_event:
        qkey = r["quarter"] or "unknown"
        b = by_quarter.setdefault(qkey, {"quarter": qkey, "baseline": 0, "final": 0, "savings": 0, "events": 0})
        b["baseline"] += r["baseline_total"]
        b["final"] += r["final_total"]
        b["savings"] += r["savings"]
        b["events"] += 1
        bucket = type_totals.get(r["auction_type"], type_totals["reverse"])
        bucket["baseline"] += r["baseline_total"]
        bucket["final"] += r["final_total"]
        bucket["savings"] += r["savings"]
        bucket["events"] += 1
    return by_quarter, type_totals

@api.get("/savings/summary")
async def savings_summary(user: dict = Depends(require_buyer())):
    q = {"status": "awarded"}
    if user["role"] != "platform_admin":
        q["tenant_id"] = user.get("tenant_id")
    events = await db.events.find(q, {
        "_id": 0, "id": 1, "title": 1, "auction_type": 1, "currency": 1,
        "awarded_at": 1, "lots": 1, "award": 1, "tenant_id": 1,
    }).sort("awarded_at", -1).to_list(2000)

    by_event = [_compute_event_savings(ev) for ev in events]
    by_quarter, type_totals = _accumulate_savings_buckets(by_event)

    total_baseline = sum(r["baseline_total"] for r in by_event)
    total_final = sum(r["final_total"] for r in by_event)
    total_savings = sum(r["savings"] for r in by_event)
    # CFO-grade: value-weighted savings rate, not arithmetic mean of per-event %.
    weighted_pct = (total_savings / total_baseline * 100.0) if total_baseline else 0.0

    quarters_sorted = sorted(by_quarter.values(), key=lambda x: x["quarter"])
    for q_ in quarters_sorted:
        for k in ("baseline", "final", "savings"):
            q_[k] = round(q_[k], 2)

    return {
        "total_events": len(by_event),
        "total_baseline": round(total_baseline, 2),
        "total_final": round(total_final, 2),
        "total_savings": round(total_savings, 2),
        "avg_savings_pct": round(weighted_pct, 2),
        "by_quarter": quarters_sorted,
        "by_type": type_totals,
        "events": by_event,
    }

@api.get("/savings/quarterly-report.csv")
async def savings_quarterly_csv(quarter: Optional[str] = None, user: dict = Depends(require_buyer())):
    """Streamed CSV report. quarter format e.g. 2026-Q1 (default: all)."""
    q = {"status": "awarded"}
    if user["role"] != "platform_admin":
        q["tenant_id"] = user.get("tenant_id")
    events = await db.events.find(q, {"_id": 0}).sort("awarded_at", -1).to_list(2000)
    rows = [_compute_event_savings(ev) for ev in events]
    if quarter:
        rows = [r for r in rows if r["quarter"] == quarter]

    import io
    import csv
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Quarter", "Awarded At", "Event ID", "Title", "Type", "Currency",
                "Baseline Total", "Final Total", "Savings/Uplift", "Savings %"])
    for r in rows:
        w.writerow([r["quarter"], r["awarded_at"], r["event_id"], r["title"],
                    r["auction_type"], r["currency"],
                    f"{r['baseline_total']:.2f}", f"{r['final_total']:.2f}",
                    f"{r['savings']:.2f}", f"{r['savings_pct']:.2f}"])
    w.writerow([])
    w.writerow(["TOTAL", "", "", "", "", "",
                f"{sum(r['baseline_total'] for r in rows):.2f}",
                f"{sum(r['final_total'] for r in rows):.2f}",
                f"{sum(r['savings'] for r in rows):.2f}", ""])

    fname = f"savings-{quarter or 'all'}.csv"
    return FastResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )

@api.get("/audit-logs.csv")
async def audit_csv(user: dict = Depends(get_current_user)):
    if user["role"] not in ROLES_BUYER and user["role"] != "platform_admin":
        raise HTTPException(403)
    q = {} if user["role"] == "platform_admin" else {"tenant_id": user.get("tenant_id")}
    docs = await db.audit_logs.find(q, {"_id": 0}).sort("created_at", -1).to_list(5000)
    import io
    import csv
    import json as _json
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Timestamp", "Actor", "Action", "Entity Type", "Entity ID", "Payload"])
    for d in docs:
        w.writerow([d["created_at"], d.get("actor_email", ""), d["action"],
                    d.get("entity_type", ""), d.get("entity_id", ""),
                    _json.dumps(d.get("payload", {}))])
    return FastResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit-log.csv"'},
    )

def _award_doc_row(la: dict, currency: str, sc_map: dict) -> tuple:
    """Returns (row_html, amount). Pure formatting helper."""
    winner = sc_map.get(la.get("winner_supplier_company_id"), "—")
    amt = la.get("winning_amount") or 0
    ov = la.get("override")
    ov_html = ""
    if ov and ov.get("decision") == "approved":
        ov_html = (
            f'<div style="font-size:11px;color:#7c3aed;margin-top:4px;">'
            f'OVERRIDE applied — reason: {ov.get("reason", "")}</div>'
        )
    row = f"""
            <tr>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;">{la['lot_name']}{ov_html}</td>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;">{winner}</td>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;text-align:right;font-family:monospace;">{currency} {amt:,.2f}</td>
            </tr>"""
    return row, amt

def _render_award_doc_html(ev: dict, sc_map: dict, *, with_print_script: bool) -> str:
    currency = ev.get("currency", "USD")
    rows = [_award_doc_row(la, currency, sc_map) for la in ev["award"]["lots"]]
    rows_html = "".join(r[0] for r in rows)
    total = sum(r[1] for r in rows)
    print_script = "<script>setTimeout(()=>window.print(), 400);</script>" if with_print_script else ""
    return f"""<!doctype html>
<html><head><meta charset="utf-8"/><title>Award Order — {ev.get('title','')}</title>
<style>
  body {{ font-family: 'IBM Plex Sans', -apple-system, sans-serif; color:#0a0a0a; max-width:820px; margin:40px auto; padding:0 24px; }}
  h1 {{ font-family:'Chivo',sans-serif; font-size:28px; margin:0 0 4px; letter-spacing:-0.01em; }}
  .meta {{ color:#475569; font-size:13px; }}
  .panel {{ border:1px solid #e2e8f0; padding:24px; margin-top:24px; }}
  table {{ width:100%; border-collapse:collapse; margin-top:12px; font-size:14px; }}
  th {{ text-align:left; font-size:11px; letter-spacing:0.1em; text-transform:uppercase; color:#475569; padding:8px 10px; border-bottom:1px solid #e2e8f0;}}
  .total {{ font-weight:700; font-size:18px; }}
  @media print {{ body {{ margin:20px; }} }}
</style></head><body>
  <div style="display:flex;justify-content:space-between;align-items:start;">
    <div>
      <div style="font-size:11px;letter-spacing:0.16em;text-transform:uppercase;color:#1d4ed8;font-weight:600;">Award order</div>
      <h1>{ev.get('title','Event')}</h1>
      <div class="meta">Event ID: <code>{ev['id']}</code></div>
      <div class="meta">Type: {ev.get('auction_type','reverse').upper()} · Currency: {currency}</div>
      <div class="meta">Awarded at: {ev.get('awarded_at','')}</div>
    </div>
    <div style="text-align:right;font-size:11px;color:#64748b;">BIDDING PLATFORM V3<br/>Award document</div>
  </div>
  <div class="panel">
    <table>
      <thead><tr><th>Lot</th><th>Awarded supplier</th><th style="text-align:right;">Amount</th></tr></thead>
      <tbody>{rows_html}</tbody>
      <tfoot>
        <tr><td colspan="2" style="padding:14px 10px;text-align:right;" class="total">Total</td>
        <td style="padding:14px 10px;text-align:right;font-family:monospace;" class="total">{currency} {total:,.2f}</td></tr>
      </tfoot>
    </table>
  </div>
  <div style="margin-top:32px;font-size:11px;color:#94a3b8;">This document is an immutable record generated from the auction outcome and audit trail.</div>
  {print_script}
</body></html>"""

@api.get("/events/{event_id}/award-document.html")
async def award_document(event_id: str, print: int = 1, user: dict = Depends(get_current_user)):
    """Print-friendly Award Order HTML (browser can save as PDF). Pass ?print=0 to skip auto-print."""
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404)
    if ev.get("status") != "awarded":
        raise HTTPException(400, "Event is not awarded")
    sc_ids = list({la.get("winner_supplier_company_id") for la in ev["award"]["lots"] if la.get("winner_supplier_company_id")})
    scs = await db.supplier_companies.find({"id": {"$in": sc_ids}}, {"_id": 0}).to_list(500) if sc_ids else []
    sc_map = {s["id"]: s["name"] for s in scs}
    html = _render_award_doc_html(ev, sc_map, with_print_script=bool(print))
    return HTMLResponse(content=html)

# ---------- Document Upload (Supplier Certs) ----------
UPLOADS_DIR = Path("/app/uploads")
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

MAX_DOC_BYTES = 8 * 1024 * 1024
ALLOWED_DOC_MIME_PREFIXES = ("image/", "application/pdf", "application/msword",
                             "application/vnd.openxmlformats-officedocument",
                             "text/plain")

def _is_allowed_doc(content_type: str) -> bool:
    return any(content_type.startswith(p) for p in ALLOWED_DOC_MIME_PREFIXES) if content_type else False

@api.post("/suppliers/me/documents")
async def upload_supplier_doc(file: UploadFile = File(...), user: dict = Depends(require_supplier())):
    sc_id = user["supplier_company_id"]
    if not file.filename:
        raise HTTPException(400, "Missing filename")
    safe_name = "".join(c for c in file.filename if c.isalnum() or c in "._- ")[:120] or "upload"
    content = await file.read()
    if len(content) > MAX_DOC_BYTES:
        raise HTTPException(413, "File too large (max 8MB)")
    content_type = file.content_type or "application/octet-stream"
    if content_type and not _is_allowed_doc(content_type):
        # Soft block: only reject obvious dangerous types (executables / scripts)
        if content_type.startswith(("application/x-msdownload", "application/x-sh",
                                    "application/x-executable", "application/x-msi")):
            raise HTTPException(415, "File type not allowed")

    stored = await storage_service.put(
        content=content,
        original_name=safe_name,
        content_type=content_type,
        prefix=f"supplier-docs/{sc_id}",
    )
    doc_id = str(uuid.uuid4())
    doc = {
        "id": doc_id,
        "supplier_company_id": sc_id,
        "original_name": safe_name,
        "storage_key": stored.storage_key,
        "storage_provider": stored.provider,
        # Back-compat: legacy code reads ``stored_name`` for local files.
        "stored_name": stored.storage_key if stored.provider == "local" else None,
        "size": stored.size,
        "content_type": stored.content_type,
        "virus_scan_status": "pending",   # placeholder for ClamAV / VirusTotal hookup
        "virus_scan_result": None,
        "uploaded_at": iso(now_utc()),
        "uploaded_by": user["id"],
    }
    await db.supplier_documents.insert_one(doc)
    out = {k: v for k, v in doc.items() if k != "_id"}
    out["url"] = f"/api/suppliers/documents/{doc_id}"
    return out

@api.get("/suppliers/me/documents")
async def list_supplier_docs(user: dict = Depends(require_supplier())):
    docs = await db.supplier_documents.find(
        {"supplier_company_id": user["supplier_company_id"]}, {"_id": 0},
    ).sort("uploaded_at", -1).to_list(200)
    return docs

@api.delete("/suppliers/me/documents/{doc_id}")
async def delete_supplier_doc(doc_id: str, user: dict = Depends(require_supplier())):
    doc = await db.supplier_documents.find_one({"id": doc_id})
    if not doc or doc["supplier_company_id"] != user["supplier_company_id"]:
        raise HTTPException(404)
    storage_key = doc.get("storage_key") or doc.get("stored_name")
    provider = doc.get("storage_provider") or "local"
    if storage_key:
        if provider == "local":
            # Legacy rows used UPLOADS_DIR/<filename>. New rows use prefixed keys.
            legacy = UPLOADS_DIR / storage_key
            if legacy.exists():
                try:
                    legacy.unlink()
                except Exception:
                    logger.exception("legacy doc unlink failed")
            await storage_service.delete(storage_key)
        else:
            await storage_service.delete(storage_key)
    await db.supplier_documents.delete_one({"id": doc_id})
    return {"ok": True}

@api.get("/suppliers/documents/{doc_id}")
async def fetch_supplier_doc(doc_id: str, user: dict = Depends(get_current_user)):
    doc = await db.supplier_documents.find_one({"id": doc_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404)
    # Buyers and admins, plus the owning supplier, may view.
    if user["role"] in ROLES_SUPPLIER and user.get("supplier_company_id") != doc["supplier_company_id"]:
        raise HTTPException(403)

    storage_key = doc.get("storage_key") or doc.get("stored_name")
    provider = doc.get("storage_provider") or "local"
    if not storage_key:
        raise HTTPException(404)

    # S3: redirect to a short-lived signed URL.
    if provider == "s3":
        url = storage_service.signed_url(storage_key, filename=doc.get("original_name"))
        if not url:
            raise HTTPException(500, "Could not generate download URL")
        return FastResponse(status_code=307, headers={"Location": url})

    # Local: legacy rows stored bare filename, newer rows use prefixed keys.
    legacy = UPLOADS_DIR / storage_key
    if legacy.exists():
        return FileResponse(str(legacy), media_type=doc["content_type"], filename=doc["original_name"])
    p = storage_service.open_path(storage_key)
    if not p:
        raise HTTPException(404)
    return FileResponse(str(p), media_type=doc["content_type"], filename=doc["original_name"])

# ---------- Webhook Subscriptions ----------
class WebhookSubIn(BaseModel):
    url: str
    event_filter: Optional[List[str]] = None

@api.get("/webhooks")
async def list_webhooks(user: dict = Depends(require_buyer())):
    subs = await db.webhook_subscriptions.find(
        {"tenant_id": user.get("tenant_id")}, {"_id": 0},
    ).sort("created_at", -1).to_list(200)
    return subs

@api.post("/webhooks")
async def create_webhook(body: WebhookSubIn, user: dict = Depends(require_buyer())):
    sub = {
        "id": str(uuid.uuid4()), "tenant_id": user.get("tenant_id"),
        "url": body.url, "event_filter": body.event_filter,
        "active": True, "created_at": iso(now_utc()),
        "created_by": user["id"],
    }
    await db.webhook_subscriptions.insert_one(sub)
    return {k: v for k, v in sub.items() if k != "_id"}

@api.delete("/webhooks/{sub_id}")
async def delete_webhook(sub_id: str, user: dict = Depends(require_buyer())):
    res = await db.webhook_subscriptions.delete_one({"id": sub_id, "tenant_id": user.get("tenant_id")})
    if res.deleted_count == 0:
        raise HTTPException(404)
    return {"ok": True}

# ---------- WebSocket Live Bidding ----------
@app.websocket("/api/ws/events/{event_id}")
async def ws_event(websocket: WebSocket, event_id: str):
    room = f"event:{event_id}"
    await ws_manager.connect(room, websocket)
    try:
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=30)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        ws_manager.disconnect(room, websocket)
    except Exception as e:
        logger.warning(f"[ws] event handler error: {e}")
        ws_manager.disconnect(room, websocket)

# ---------- MFA (Email OTP — stubbed delivery) ----------
class MfaSetupIn(BaseModel):
    email: EmailStr

class MfaVerifyIn(BaseModel):
    email: EmailStr
    code: str

def _send_otp_stub(email: str, code: str) -> None:
    """Deprecated — kept for backward compatibility, real send goes through EmailService."""
    logger.info(f"[MFA STUB] OTP for {email}: {code}")

@api.post("/auth/mfa/setup")
async def mfa_setup(body: MfaSetupIn, user: dict = Depends(get_current_user)):
    if user["email"].lower() != body.email.lower():
        raise HTTPException(403, "Email mismatch")
    code = f"{secrets.randbelow(1_000_000):06d}"
    await db.mfa_otps.update_one(
        {"email": body.email.lower()},
        {"$set": {
            "email": body.email.lower(), "code": code,
            "expires_at": iso(now_utc() + timedelta(minutes=5)),
            "consumed": False, "created_at": iso(now_utc()),
        }},
        upsert=True,
    )
    # Real send via EmailService (provider switches via EMAIL_PROVIDER env).
    subject, html, text = render_otp_email(code, ttl_minutes=5)
    result = await email_service.send(
        to=body.email,
        subject=subject,
        html=html,
        text=text,
        category="mfa",
        meta={"user_id": user["id"]},
    )
    if not result.ok:
        logger.warning("mfa email send failed via %s: %s", result.provider, result.error)
    # Dev-only convenience: return the code in development so flow is testable.
    return {
        "sent": True,
        "provider": result.provider,
        "dev_code": code if os.environ.get("ENV", "dev") != "production" else None,
    }

@api.post("/auth/mfa/verify")
async def mfa_verify(body: MfaVerifyIn, user: dict = Depends(get_current_user)):
    rec = await db.mfa_otps.find_one({"email": body.email.lower()})
    if not rec:
        raise HTTPException(400, "No OTP issued")
    if rec.get("consumed"):
        raise HTTPException(400, "OTP already used")
    if datetime.fromisoformat(rec["expires_at"]) < now_utc():
        raise HTTPException(400, "OTP expired")
    if rec["code"] != body.code:
        raise HTTPException(400, "Invalid OTP")
    await db.mfa_otps.update_one({"email": body.email.lower()}, {"$set": {"consumed": True}})
    await db.users.update_one({"id": user["id"]}, {"$set": {"mfa_enabled": True}})
    await audit(user, "mfa.enabled", "user", user["id"], {})
    return {"ok": True}

# ---------- Emergent Google Auth ----------
EMERGENT_AUTH_BASE = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"

class GoogleSessionIn(BaseModel):
    session_id: str
    role: Optional[Literal["buyer_admin", "supplier_admin"]] = "buyer_admin"
    company_name: Optional[str] = None

@api.post("/auth/google/session")
async def google_session(body: GoogleSessionIn, response: Response):
    """REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH"""
    async with httpx.AsyncClient(timeout=10.0) as c:
        r = await c.get(EMERGENT_AUTH_BASE, headers={"X-Session-ID": body.session_id})
        if r.status_code != 200:
            raise HTTPException(401, "Invalid session_id")
        data = r.json()
    email = data["email"].lower()
    name = data.get("name") or email.split("@")[0]
    user = await db.users.find_one({"email": email})
    if not user:
        # Provision new user
        user_id = str(uuid.uuid4())
        company = body.company_name or f"{name}'s Workspace"
        user_doc = {
            "id": user_id, "email": email, "name": name, "role": body.role,
            "company_name": company, "created_at": iso(now_utc()),
            "auth_provider": "google", "password_hash": "",
        }
        if body.role == "buyer_admin":
            tid = str(uuid.uuid4())
            await db.tenants.insert_one({"id": tid, "name": company, "created_at": iso(now_utc())})
            user_doc["tenant_id"] = tid
        else:
            sc_id = str(uuid.uuid4())
            await db.supplier_companies.insert_one({
                "id": sc_id, "name": company, "categories": [], "service_areas": [],
                "status": "pending", "description": "", "created_at": iso(now_utc()),
            })
            user_doc["supplier_company_id"] = sc_id
        await db.users.insert_one(user_doc)
        user = user_doc
    token = create_access_token(user["id"], email, user["role"])
    set_auth_cookie(response, token)
    return {"user": serialize_doc(user), "access_token": token}

# ---------- Stripe Billing ----------
STRIPE_API_KEY = os.environ.get("STRIPE_API_KEY", "")

PLANS = {
    "buyer_pro":         {"name": "Buyer Pro",        "amount": 199.00, "currency": "usd"},
    "buyer_enterprise":  {"name": "Buyer Enterprise", "amount": 999.00, "currency": "usd"},
}

class CheckoutIn(BaseModel):
    plan_id: Literal["buyer_pro", "buyer_enterprise"]
    origin_url: str

@api.get("/billing/plans")
async def billing_plans(user: dict = Depends(get_current_user)):
    return [{"id": k, **v} for k, v in PLANS.items()]

@api.post("/billing/checkout")
async def billing_checkout(body: CheckoutIn, request: Request, user: dict = Depends(require_buyer())):
    from emergentintegrations.payments.stripe.checkout import StripeCheckout, CheckoutSessionRequest
    if body.plan_id not in PLANS:
        raise HTTPException(400, "Invalid plan")
    plan = PLANS[body.plan_id]
    success_url = f"{body.origin_url.rstrip('/')}/billing/success?session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{body.origin_url.rstrip('/')}/billing/cancel"
    host_url = str(request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    sc = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=webhook_url)
    req = CheckoutSessionRequest(
        amount=float(plan["amount"]), currency=plan["currency"],
        success_url=success_url, cancel_url=cancel_url,
        metadata={"plan_id": body.plan_id, "tenant_id": user.get("tenant_id") or "", "user_id": user["id"]},
    )
    session = await sc.create_checkout_session(req)
    await db.payment_transactions.insert_one({
        "id": str(uuid.uuid4()),
        "session_id": session.session_id,
        "user_id": user["id"], "tenant_id": user.get("tenant_id"),
        "plan_id": body.plan_id, "amount": plan["amount"], "currency": plan["currency"],
        "payment_status": "initiated", "status": "pending",
        "metadata": req.metadata,
        "created_at": iso(now_utc()), "updated_at": iso(now_utc()),
    })
    return {"url": session.url, "session_id": session.session_id}

@api.get("/billing/checkout/status/{session_id}")
async def billing_checkout_status(session_id: str, request: Request, user: dict = Depends(get_current_user)):
    from emergentintegrations.payments.stripe.checkout import StripeCheckout
    host_url = str(request.base_url).rstrip("/")
    sc = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=f"{host_url}/api/webhook/stripe")
    rec = await db.payment_transactions.find_one({"session_id": session_id})
    try:
        st = await sc.get_checkout_status(session_id)
    except Exception as e:
        logger.warning(f"[billing] get_checkout_status failed for {session_id}: {e}")
        # Graceful: return last-known state instead of 500.
        if rec:
            return {"payment_status": rec.get("payment_status", "unknown"),
                    "status": rec.get("status", "unknown"),
                    "amount_total": rec.get("amount"),
                    "currency": rec.get("currency"),
                    "error": "upstream_unavailable"}
        return {"payment_status": "unknown", "status": "unknown", "error": "upstream_unavailable"}

    # `st` is only reached when the upstream call succeeded.
    already_paid = rec and rec.get("payment_status") == "paid"
    update = {"payment_status": st.payment_status, "status": st.status, "updated_at": iso(now_utc())}
    await db.payment_transactions.update_one({"session_id": session_id}, {"$set": update})
    if st.payment_status == "paid" and not already_paid and rec:
        tenant_id = rec.get("tenant_id")
        if tenant_id:
            await db.tenants.update_one(
                {"id": tenant_id},
                {"$set": {"subscription_status": "active", "plan_id": rec.get("plan_id"),
                          "subscription_updated_at": iso(now_utc())}},
            )
    return {"payment_status": st.payment_status, "status": st.status,
            "amount_total": st.amount_total, "currency": st.currency}

@api.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    from emergentintegrations.payments.stripe.checkout import StripeCheckout
    body = await request.body()
    host_url = str(request.base_url).rstrip("/")
    sc = StripeCheckout(api_key=STRIPE_API_KEY, webhook_url=f"{host_url}/api/webhook/stripe")
    try:
        evt = await sc.handle_webhook(body, request.headers.get("Stripe-Signature"))
    except Exception as e:
        logger.error(f"stripe webhook error: {e}")
        raise HTTPException(400, "Bad webhook")
    if evt.session_id:
        await db.payment_transactions.update_one(
            {"session_id": evt.session_id},
            {"$set": {"payment_status": evt.payment_status, "updated_at": iso(now_utc()),
                      "last_event": evt.event_type}},
        )
    return {"ok": True}

# ---------- Anti-gaming (admin) ----------
@api.get("/anti-gaming/summary")
async def anti_gaming_summary(user: dict = Depends(require_buyer())):
    # Simple collusion analytics: suppliers sharing the same client IP across recent bids.
    cutoff = now_utc() - timedelta(days=30)
    pipe = [
        {"$match": {"ts": {"$gte": cutoff}}},
        {"$group": {"_id": {"ip": "$ip", "supplier": "$supplier_company_id"},
                    "events": {"$addToSet": "$event_id"}, "count": {"$sum": 1}}},
        {"$group": {"_id": "$_id.ip",
                    "suppliers": {"$addToSet": "$_id.supplier"},
                    "total_bids": {"$sum": "$count"}}},
        {"$match": {"_id": {"$ne": None}}},
        {"$project": {"_id": 0, "ip": "$_id", "suppliers": 1, "total_bids": 1,
                       "supplier_count": {"$size": "$suppliers"}}},
        {"$sort": {"supplier_count": -1, "total_bids": -1}},
        {"$limit": 50},
    ]
    rows = await db.bid_events.aggregate(pipe).to_list(50)
    suspicious = [r for r in rows if r["supplier_count"] > 1]
    velocity = await db.bid_events.aggregate([
        {"$match": {"ts": {"$gte": cutoff}}},
        {"$group": {"_id": "$supplier_company_id", "bids": {"$sum": 1}}},
        {"$sort": {"bids": -1}}, {"$limit": 10},
        {"$project": {"_id": 0, "supplier_company_id": "$_id", "bids": 1}},
    ]).to_list(10)
    return {"shared_ip_clusters": suspicious, "top_bidders_30d": velocity}

# ---------- Advanced Analytics ----------
@api.get("/analytics/savings-targets")
async def savings_targets(user: dict = Depends(require_buyer())):
    """Per-quarter target tracker: target=10% of baseline (configurable later)."""
    s = await savings_summary(user)  # reuse
    out = []
    for q in s["by_quarter"]:
        target = round(q["baseline"] * 0.10, 2)
        achieved_pct = (q["savings"] / target * 100.0) if target else 0
        status_color = "green" if achieved_pct >= 100 else ("amber" if achieved_pct >= 75 else "red")
        out.append({**q, "target": target, "achieved_pct": round(achieved_pct, 1), "status": status_color})
    return {"quarters": out}

@api.get("/analytics/supplier-scorecards")
async def supplier_scorecards(user: dict = Depends(require_buyer())):
    """Per-supplier: invitations, bids placed, wins, win-rate, avg savings %."""
    q = {"status": "awarded"}
    if user["role"] != "platform_admin":
        q["tenant_id"] = user.get("tenant_id")
    events = await db.events.find(q, {
        "_id": 0, "id": 1, "invited_supplier_company_ids": 1, "award": 1,
    }).to_list(2000)
    sc_stats: dict = {}
    for ev in events:
        for sid in ev.get("invited_supplier_company_ids", []):
            d = sc_stats.setdefault(sid, {"invitations": 0, "wins": 0, "amount_won": 0.0})
            d["invitations"] += 1
        for la in (ev.get("award") or {}).get("lots", []):
            sid = la.get("winner_supplier_company_id")
            if sid:
                d = sc_stats.setdefault(sid, {"invitations": 0, "wins": 0, "amount_won": 0.0})
                d["wins"] += 1
                d["amount_won"] += la.get("winning_amount") or 0
    if not sc_stats:
        return {"scorecards": []}
    scs = await db.supplier_companies.find(
        {"id": {"$in": list(sc_stats.keys())}}, {"_id": 0},
    ).to_list(1000)
    out = []
    for sc in scs:
        d = sc_stats.get(sc["id"], {})
        invs = d.get("invitations", 0)
        wins = d.get("wins", 0)
        out.append({
            "supplier_id": sc["id"], "name": sc["name"], "categories": sc.get("categories", []),
            "invitations": invs, "wins": wins,
            "win_rate_pct": round(wins / invs * 100.0, 1) if invs else 0,
            "amount_won": round(d.get("amount_won", 0.0), 2),
        })
    out.sort(key=lambda x: (-x["wins"], -x["amount_won"]))
    return {"scorecards": out}

@api.get("/analytics/override-rate")
async def override_rate(user: dict = Depends(require_buyer())):
    q = {"status": "awarded"}
    if user["role"] != "platform_admin":
        q["tenant_id"] = user.get("tenant_id")
    events = await db.events.find(q, {"_id": 0, "id": 1, "award": 1}).to_list(2000)
    total_lots = 0
    overridden = 0
    proposed = 0
    rejected = 0
    for ev in events:
        for la in (ev.get("award") or {}).get("lots", []):
            total_lots += 1
            ov = la.get("override")
            if ov:
                proposed += 1
                if ov.get("decision") == "approved":
                    overridden += 1
                elif ov.get("decision") == "rejected":
                    rejected += 1
    return {
        "total_awarded_lots": total_lots,
        "proposed": proposed,
        "approved_overrides": overridden,
        "rejected_overrides": rejected,
        "override_rate_pct": round(overridden / total_lots * 100.0, 1) if total_lots else 0,
    }

# ---------- Audit ----------
@api.get("/audit-logs")
async def list_audit(user: dict = Depends(get_current_user)):
    if user["role"] not in ROLES_BUYER and user["role"] != "platform_admin":
        raise HTTPException(403)
    q = {}
    if user["role"] in ROLES_BUYER and user["role"] != "platform_admin":
        q = {"tenant_id": user.get("tenant_id")}
    docs = await db.audit_logs.find(q, {"_id": 0}).sort("created_at", -1).limit(500).to_list(500)
    return docs

# ---------- Webhook Deliveries (Reliability Observability) ----------
@api.get("/webhooks/deliveries")
async def list_webhook_deliveries(
    status_filter: Optional[str] = None,
    user: dict = Depends(require_buyer()),
):
    q = {"tenant_id": user.get("tenant_id")} if user["role"] != "platform_admin" else {}
    if status_filter:
        q["status"] = status_filter
    rows = await db.webhook_deliveries.find(
        q,
        {"_id": 0, "body": 0},   # body can be large — exclude from listing
    ).sort("created_at", -1).limit(200).to_list(200)
    return rows

@api.get("/webhooks/stats")
async def webhook_stats(user: dict = Depends(require_buyer())):
    tenant = user.get("tenant_id") if user["role"] != "platform_admin" else None
    return await webhook_dispatcher.stats(tenant_id=tenant)

@api.post("/webhooks/deliveries/{delivery_id}/retry")
async def retry_webhook_delivery(delivery_id: str, user: dict = Depends(require_buyer())):
    q = {"id": delivery_id}
    if user["role"] != "platform_admin":
        q["tenant_id"] = user.get("tenant_id")
    row = await db.webhook_deliveries.find_one(q, {"_id": 0})
    if not row:
        raise HTTPException(404)
    if row["status"] not in ("failed", "dead"):
        # Allow retry for dead/failed only — pending is already queued.
        raise HTTPException(400, f"Cannot retry status={row['status']}")
    await db.webhook_deliveries.update_one(
        {"id": delivery_id},
        {"$set": {
            "status": "pending",
            "next_attempt_at": iso(now_utc()),
            "updated_at": iso(now_utc()),
        }},
    )
    await audit(user, "webhook.retry", "webhook_delivery", delivery_id, {"action": row["action"]})
    return {"ok": True}

# ---------- Email Log (Audit / Observability) ----------
@api.get("/admin/email-log")
async def list_email_log(user: dict = Depends(get_current_user)):
    if user["role"] != "platform_admin":
        raise HTTPException(403, "Platform admin only")
    rows = await db.email_log.find({}, {"_id": 0}).sort("created_at", -1).limit(200).to_list(200)
    return rows

# ---------- Anti-Gaming: Collusion Analytics (Enterprise Dashboard) ----------
async def _tenant_event_ids(user: dict) -> Optional[List[str]]:
    """Return the list of event ids owned by the user's tenant.

    Platform admins are unrestricted (returns ``None``).
    """
    if user["role"] == "platform_admin":
        return None
    evs = await db.events.find(
        {"tenant_id": user.get("tenant_id")},
        {"_id": 0, "id": 1},
    ).to_list(5000)
    return [e["id"] for e in evs]


async def _collusion_shared_ip(bid_match: dict) -> list:
    """Distinct suppliers placing bids from the same IP within the window."""
    return await db.bid_events.aggregate([
        {"$match": bid_match},
        {"$group": {"_id": {"ip": "$ip", "supplier": "$supplier_company_id"},
                    "events": {"$addToSet": "$event_id"}, "bids": {"$sum": 1}}},
        {"$group": {"_id": "$_id.ip",
                    "suppliers": {"$addToSet": "$_id.supplier"},
                    "total_bids": {"$sum": "$bids"},
                    "events": {"$addToSet": "$events"}}},
        {"$match": {"_id": {"$ne": None}}},
        {"$project": {"_id": 0, "ip": "$_id", "suppliers": 1, "total_bids": 1,
                       "supplier_count": {"$size": "$suppliers"}}},
        {"$match": {"supplier_count": {"$gt": 1}}},
        {"$sort": {"supplier_count": -1, "total_bids": -1}},
        {"$limit": 25},
    ]).to_list(25)


async def _collusion_burst_velocity(bid_match: dict) -> list:
    """≥5 bids by the same supplier inside a 5-second window on the same event."""
    return await db.bid_events.aggregate([
        {"$match": bid_match},
        {"$group": {
            "_id": {
                "supplier": "$supplier_company_id",
                "event": "$event_id",
                "bucket": {"$dateTrunc": {"date": "$ts", "unit": "second", "binSize": 5}},
            },
            "bids": {"$sum": 1},
        }},
        {"$match": {"bids": {"$gte": 5}}},
        {"$group": {"_id": "$_id.supplier",
                    "events": {"$addToSet": "$_id.event"},
                    "burst_windows": {"$sum": 1},
                    "max_burst": {"$max": "$bids"}}},
        {"$project": {"_id": 0, "supplier_company_id": "$_id",
                       "events": 1, "burst_windows": 1, "max_burst": 1}},
        {"$sort": {"burst_windows": -1}},
        {"$limit": 25},
    ]).to_list(25)


async def _collusion_tight_spreads(user: dict, *, threshold_pct: float = 0.5) -> list:
    """Awarded lots whose winner-vs-runner-up gap is within ``threshold_pct``."""
    awarded_q = {"status": "awarded"}
    if user["role"] != "platform_admin":
        awarded_q["tenant_id"] = user.get("tenant_id")
    awarded = await db.events.find(awarded_q, {
        "_id": 0, "id": 1, "title": 1, "award": 1, "auction_type": 1,
    }).sort("created_at", -1).to_list(200)
    out: list = []
    for ev in awarded:
        for la in (ev.get("award") or {}).get("lots", []):
            top = la.get("winning_amount") or 0
            second = la.get("second_best_amount") or 0
            if top <= 0 or second <= 0:
                continue
            gap_pct = abs(top - second) / max(top, second) * 100.0
            if gap_pct > threshold_pct:
                continue
            out.append({
                "event_id": ev["id"],
                "title": ev.get("title"),
                "lot_id": la.get("lot_id"),
                "winner": la.get("winner_supplier_company_id"),
                "winning_amount": top,
                "second_best_amount": second,
                "gap_pct": round(gap_pct, 3),
            })
    return out


def _collusion_aggregate_scores(shared_ip: list, burst: list, tight: list) -> dict:
    """Combine per-signal hits into a single 0-100 supplier score."""
    scores: dict = {}
    for row in shared_ip:
        for sid in row["suppliers"]:
            scores[sid] = scores.get(sid, 0) + 25
    for row in burst:
        sid = row["supplier_company_id"]
        scores[sid] = scores.get(sid, 0) + min(40, row["burst_windows"] * 8)
    for row in tight:
        sid = row.get("winner")
        if sid:
            scores[sid] = scores.get(sid, 0) + 20
    return scores


def _score_level(score: int) -> str:
    if score >= 60:
        return "high"
    if score >= 30:
        return "medium"
    return "low"


async def _collusion_score_rows(scores: dict) -> list:
    """Hydrate supplier names + level labels and sort high-to-low."""
    if not scores:
        return []
    scs = await db.supplier_companies.find(
        {"id": {"$in": list(scores.keys())}}, {"_id": 0, "id": 1, "name": 1},
    ).to_list(500)
    name_map = {s["id"]: s["name"] for s in scs}
    rows = [
        {
            "supplier_company_id": sid,
            "name": name_map.get(sid, "Unknown"),
            "score": min(100, score),
            "level": _score_level(score),
        }
        for sid, score in scores.items()
    ]
    rows.sort(key=lambda r: -r["score"])
    return rows


@api.get("/anti-gaming/collusion")
async def anti_gaming_collusion(
    days: int = 30,
    user: dict = Depends(require_buyer()),
):
    """
    Collusion-style analytics surfaced for enterprise buyers.

    Signals computed from ``bid_events`` (timing/IP signal) and ``bids``:
      * shared_ip — distinct suppliers placing bids from the same IP
      * burst_velocity — supplier_companies bursting bids in <2s windows
      * tight_spreads — winning vs second-best price within 0.5%
      * suspicious_score (0-100) per supplier
    """
    cutoff = now_utc() - timedelta(days=max(1, min(days, 90)))
    tenant_event_ids = await _tenant_event_ids(user)

    bid_match: dict = {"ts": {"$gte": cutoff}}
    if tenant_event_ids is not None:
        bid_match["event_id"] = {"$in": tenant_event_ids}

    shared_ip = await _collusion_shared_ip(bid_match)
    burst = await _collusion_burst_velocity(bid_match)
    tight = await _collusion_tight_spreads(user)
    scores = _collusion_aggregate_scores(shared_ip, burst, tight)
    score_rows = await _collusion_score_rows(scores)

    return {
        "window_days": days,
        "shared_ip_clusters": shared_ip,
        "burst_velocity": burst,
        "tight_spreads": tight,
        "supplier_scores": score_rows,
    }

# ---------- Break-Glass Identity Reveal (Platform admin only) ----------
class BreakGlassIn(BaseModel):
    reason: str = Field(min_length=30, max_length=500)

@api.post("/events/{event_id}/break-glass")
async def break_glass_reveal(event_id: str, body: BreakGlassIn, user: dict = Depends(get_current_user)):
    """
    Reveal masked supplier identities for an event during a live or recently
    closed auction. Restricted to platform_admin. Every invocation is recorded
    in ``break_glass_reveals`` AND the tamper-evident audit chain. The event's
    invited buyers are notified by email.
    """
    if user["role"] != "platform_admin":
        raise HTTPException(403, "Break-glass restricted to platform_admin")
    reason = (body.reason or "").strip()
    if len(reason) < 30:
        raise HTTPException(400, "Reason must be at least 30 characters")

    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404, "Event not found")

    sc_ids = ev.get("invited_supplier_company_ids", [])
    suppliers = []
    if sc_ids:
        suppliers = await db.supplier_companies.find(
            {"id": {"$in": sc_ids}},
            {"_id": 0, "id": 1, "name": 1, "categories": 1, "service_areas": 1},
        ).to_list(500)

    reveal_id = str(uuid.uuid4())
    record = {
        "id": reveal_id,
        "event_id": event_id,
        "tenant_id": ev.get("tenant_id"),
        "actor_id": user["id"],
        "actor_email": user["email"],
        "reason": reason,
        "revealed_supplier_ids": [s["id"] for s in suppliers],
        "created_at": iso(now_utc()),
    }
    await db.break_glass_reveals.insert_one(record)
    await audit(user, "event.break_glass_reveal", "event", event_id, {
        "reveal_id": reveal_id,
        "reason": reason,
        "supplier_count": len(suppliers),
    })

    # Notify the buyer tenant's admins (best-effort).
    if ev.get("tenant_id"):
        admins = await db.users.find(
            {"tenant_id": ev["tenant_id"], "role": {"$in": list(ROLES_BUYER)}},
            {"_id": 0, "email": 1},
        ).to_list(50)
        for a in admins:
            try:
                await email_service.send(
                    to=a["email"],
                    subject=f"[BREAK-GLASS] Supplier identities revealed on event {ev.get('title','')}",
                    html=f"<p>Platform admin <b>{user['email']}</b> revealed masked supplier "
                         f"identities for event <b>{ev.get('title','')}</b>.</p>"
                         f"<p><b>Reason:</b> {reason}</p>"
                         f"<p>This event is permanently recorded in the audit log.</p>",
                    category="break_glass",
                    meta={"event_id": event_id, "reveal_id": reveal_id},
                )
            except Exception:
                logger.exception("break-glass notification email failed")

    return {
        "ok": True,
        "reveal_id": reveal_id,
        "suppliers": suppliers,
        "audit_chained": True,
    }

@api.get("/events/{event_id}/break-glass")
async def list_break_glass(event_id: str, user: dict = Depends(get_current_user)):
    if user["role"] != "platform_admin" and user["role"] not in ROLES_BUYER:
        raise HTTPException(403)
    q = {"event_id": event_id}
    if user["role"] in ROLES_BUYER and user["role"] != "platform_admin":
        q["tenant_id"] = user.get("tenant_id")
    rows = await db.break_glass_reveals.find(q, {"_id": 0}).sort("created_at", -1).to_list(50)
    return rows

# ---------- Stats ----------
@api.get("/stats")
async def stats(user: dict = Depends(get_current_user)):
    if user["role"] in ROLES_BUYER or user["role"] == "platform_admin":
        q = {} if user["role"] == "platform_admin" else {"tenant_id": user.get("tenant_id")}
        events = await db.events.find(q, {"_id": 0, "id": 1, "status": 1}).to_list(2000)
        suppliers_count = await db.supplier_companies.count_documents({})
        return {
            "scope": "buyer",
            "total_events": len(events),
            "live": sum(1 for e in events if e["status"] == "live"),
            "draft": sum(1 for e in events if e["status"] == "draft"),
            "submitted": sum(1 for e in events if e["status"] == "submitted"),
            "approved": sum(1 for e in events if e["status"] == "approved"),
            "awarded": sum(1 for e in events if e["status"] == "awarded"),
            "closed": sum(1 for e in events if e["status"] == "closed"),
            "suppliers_count": suppliers_count,
        }
    # supplier
    sc_id = user.get("supplier_company_id")
    invitations = await db.events.count_documents({"invited_supplier_company_ids": sc_id})
    live_events = await db.events.count_documents({"invited_supplier_company_ids": sc_id, "status": "live"})
    my_bids = await db.bids.count_documents({"supplier_company_id": sc_id})
    return {"scope": "supplier", "invitations": invitations, "live_events": live_events, "my_bids": my_bids}

# ---------- Health ----------
@api.get("/")
async def root():
    return {"app": "Bidding Platform V3", "status": "ok"}

# ---------- Init ----------
async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.events.create_index("tenant_id")
    await db.events.create_index("status")
    await db.bids.create_index([("event_id", 1), ("lot_id", 1), ("amount", 1)])
    await db.supplier_companies.create_index("name")
    await db.audit_logs.create_index("created_at")
    await db.bid_events.create_index([("ts", -1)])
    await db.bid_events.create_index([("supplier_company_id", 1), ("event_id", 1), ("ts", -1)])
    await db.webhook_subscriptions.create_index("tenant_id")
    await db.payment_transactions.create_index("session_id", unique=True)
    await db.mfa_otps.create_index("email")
    await db.supplier_documents.create_index("supplier_company_id")
    await db.webhook_deliveries.create_index([("status", 1), ("next_attempt_at", 1)])
    await db.webhook_deliveries.create_index([("tenant_id", 1), ("created_at", -1)])
    await db.email_log.create_index([("created_at", -1)])
    await db.email_log.create_index([("category", 1), ("ok", 1)])
    await db.break_glass_reveals.create_index([("event_id", 1), ("created_at", -1)])

async def _seed_admin():
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@biddingplatform.com")
    admin_pw = os.environ.get("ADMIN_PASSWORD", "Admin@123")
    if await db.users.find_one({"email": admin_email}):
        return
    await db.users.insert_one({
        "id": str(uuid.uuid4()),
        "email": admin_email,
        "password_hash": hash_password(admin_pw),
        "name": "Platform Admin",
        "role": "platform_admin",
        "company_name": "Platform",
        "created_at": iso(now_utc()),
    })

async def _seed_buyer(email: str, name: str, password: str, company: str):
    if await db.users.find_one({"email": email}):
        return
    tid = str(uuid.uuid4())
    await db.tenants.insert_one({"id": tid, "name": company, "created_at": iso(now_utc())})
    await db.users.insert_one({
        "id": str(uuid.uuid4()),
        "email": email,
        "password_hash": hash_password(password),
        "name": name,
        "role": "buyer_admin",
        "company_name": company,
        "tenant_id": tid,
        "created_at": iso(now_utc()),
    })

async def _seed_supplier(email: str, name: str, password: str, company: str,
                         categories: list, service_areas: list, description: str):
    if await db.users.find_one({"email": email}):
        return
    sc_id = str(uuid.uuid4())
    await db.supplier_companies.insert_one({
        "id": sc_id, "name": company,
        "categories": categories, "service_areas": service_areas,
        "status": "approved", "description": description,
        "created_at": iso(now_utc()),
    })
    await db.users.insert_one({
        "id": str(uuid.uuid4()),
        "email": email,
        "password_hash": hash_password(password),
        "name": name,
        "role": "supplier_admin",
        "company_name": company,
        "supplier_company_id": sc_id,
        "created_at": iso(now_utc()),
    })

async def seed_data():
    await _seed_admin()
    await _seed_buyer("buyer@acme.com", "Alice Buyer", "Buyer@123", "Acme Corp")
    await _seed_supplier(
        "supplier@globex.com", "Bob Supplier", "Supplier@123", "Globex Industries",
        ["IT Hardware", "Office Supplies"], ["US", "EU"],
        "Reliable supplier of IT hardware and office supplies.",
    )
    await _seed_supplier(
        "supplier@initech.com", "Carol Initech", "Supplier@123", "Initech Solutions",
        ["IT Services", "Consulting"], ["US"],
        "IT services and software consulting.",
    )

@app.on_event("startup")
async def on_startup():
    await ensure_indexes()
    await seed_data()
    webhook_dispatcher.start()
    logger.info("Startup complete: indexes + seed data ensured")

@app.on_event("shutdown")
async def on_shutdown():
    await webhook_dispatcher.stop()
    client.close()

# ---------- App wiring ----------
app.include_router(api)

cors_origins_env = os.environ.get("CORS_ORIGINS", "*")
if cors_origins_env.strip() == "*":
    allow_origins = ["*"]
else:
    allow_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()]
    # Always allow our own preview/prod frontend URL if configured.
    fe = os.environ.get("FRONTEND_URL", "").strip()
    if fe and fe not in allow_origins:
        allow_origins.append(fe)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
