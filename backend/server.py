from dotenv import load_dotenv
from pathlib import Path
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os
import logging
import uuid
import jwt
import bcrypt
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal

from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, status
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, ConfigDict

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

async def audit(actor: dict, action: str, entity_type: str, entity_id: str, payload: dict = None):
    # Resolve tenant_id from the entity when possible so cross-actor events
    # (supplier-triggered extension, admin-decided override) remain visible to
    # the owning buyer tenant's audit log.
    tenant_id = actor.get("tenant_id")
    if entity_type == "event" and entity_id:
        ev = await db.events.find_one({"id": entity_id}, {"_id": 0, "tenant_id": 1})
        if ev and ev.get("tenant_id"):
            tenant_id = ev["tenant_id"]
    log = {
        "id": str(uuid.uuid4()),
        "tenant_id": tenant_id,
        "actor_id": actor["id"],
        "actor_email": actor["email"],
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "payload": payload or {},
        "created_at": iso(now_utc()),
    }
    await db.audit_logs.insert_one(log)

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

@api.post("/events/{event_id}/award")
async def award_event(event_id: str, user: dict = Depends(get_current_user)):
    if user["role"] not in ("buyer_approver", "buyer_admin", "platform_admin"):
        raise HTTPException(403, "Approver role required")
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404)
    if ev["status"] != "closed":
        raise HTTPException(400, "Event must be closed before award")

    forward = _is_forward(ev)
    sort_dir = -1 if forward else 1  # forward: highest first; reverse: lowest first
    award = {"lots": [], "decided_by": user["id"], "decided_at": iso(now_utc())}
    for lot in ev["lots"]:
        bids = await db.bids.find(
            {"event_id": event_id, "lot_id": lot["id"]}, {"_id": 0}
        ).sort([("amount", sort_dir), ("created_at", 1)]).to_list(500)
        winner = bids[0] if bids else None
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
async def place_bid(event_id: str, body: BidIn, user: dict = Depends(require_supplier())):
    ev = await db.events.find_one({"id": event_id}, {"_id": 0})
    if not ev:
        raise HTTPException(404, "Event not found")
    if ev["status"] != "live":
        raise HTTPException(400, "Event is not live")
    if user["supplier_company_id"] not in ev.get("invited_supplier_company_ids", []):
        raise HTTPException(403, "You are not invited to this event")
    if now_utc() > datetime.fromisoformat(ev["ends_at"]):
        raise HTTPException(400, "Event has ended")

    lot = next((lt for lt in ev["lots"] if lt["id"] == body.lot_id), None)
    if not lot:
        raise HTTPException(400, "Invalid lot")

    forward = _is_forward(ev)
    best_amt = await _current_best_amount(event_id, body.lot_id, lot["starting_price"], forward=forward)
    min_step = _calc_min_step(best_amt, ev["bid_increment_type"], ev["bid_increment_value"])
    _validate_bid_amount(body.amount, best_amt, min_step, forward=forward)

    bid_id = str(uuid.uuid4())
    bid_doc = {
        "id": bid_id,
        "event_id": event_id,
        "lot_id": body.lot_id,
        "supplier_company_id": user["supplier_company_id"],
        "supplier_user_id": user["id"],
        "amount": body.amount,
        "lead_time_days": body.lead_time_days,
        "created_at": iso(now_utc()),
    }
    await db.bids.insert_one(bid_doc)

    new_best = await _current_best_amount(event_id, body.lot_id, lot["starting_price"], forward=forward)
    await db.events.update_one(
        {"id": event_id, "lots.id": body.lot_id},
        {"$set": {"lots.$.current_best": new_best}},
    )
    extended_to = await _maybe_extend_event(ev)
    if extended_to:
        await audit(user, "event.extended", "event", event_id, {"new_ends_at": extended_to})
    await audit(user, "bid.place", "bid", bid_id, {"event_id": event_id, "lot_id": body.lot_id, "amount": body.amount})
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
    events = await db.events.find(q, {"_id": 0}).sort("awarded_at", -1).to_list(2000)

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

    from fastapi.responses import Response as FastResponse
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
    from fastapi.responses import Response as FastResponse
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
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html)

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
    logger.info("Startup complete: indexes + seed data ensured")

@app.on_event("shutdown")
async def on_shutdown():
    client.close()

# ---------- App wiring ----------
app.include_router(api)

frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:3000")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[frontend_url, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
