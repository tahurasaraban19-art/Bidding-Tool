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
    auction_type: Literal["reverse"] = "reverse"
    currency: str = "USD"
    bid_increment_type: Literal["fixed", "percentage", "none"] = "fixed"
    bid_increment_value: float = 1.0
    tie_breaker: Literal["earliest", "lead_time", "none"] = "earliest"
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: Optional[int] = 60
    lots: List[LotIn]
    invited_supplier_company_ids: List[str] = []

class EventUpdateIn(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    bid_increment_type: Optional[Literal["fixed", "percentage", "none"]] = None
    bid_increment_value: Optional[float] = None
    tie_breaker: Optional[Literal["earliest", "lead_time", "none"]] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: Optional[int] = None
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
    log = {
        "id": str(uuid.uuid4()),
        "tenant_id": actor.get("tenant_id"),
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

    award = {"lots": [], "decided_by": user["id"], "decided_at": iso(now_utc())}
    for lot in ev["lots"]:
        bids = await db.bids.find({"event_id": event_id, "lot_id": lot["id"]}, {"_id": 0}).sort([("amount", 1), ("created_at", 1)]).to_list(500)
        winner = bids[0] if bids else None
        award["lots"].append({
            "lot_id": lot["id"],
            "lot_name": lot["name"],
            "winner_supplier_company_id": winner["supplier_company_id"] if winner else None,
            "winning_amount": winner["amount"] if winner else None,
            "winning_bid_id": winner["id"] if winner else None,
            "total_bids": len(bids),
        })
    await db.events.update_one({"id": event_id}, {"$set": {"status": "awarded", "awarded_at": iso(now_utc()), "award": award}})
    await audit(user, "event.awarded", "event", event_id, {"lots": len(award["lots"])})
    return await db.events.find_one({"id": event_id}, {"_id": 0})

# ---------- Bid logic helpers ----------
def _calc_min_decrement(best_amount: float, inc_type: str, inc_val: float) -> float:
    if inc_type == "fixed":
        return inc_val
    if inc_type == "percentage":
        return best_amount * (inc_val / 100.0)
    return 0.0

async def _current_best_amount(event_id: str, lot_id: str, fallback: float) -> float:
    best = await db.bids.find(
        {"event_id": event_id, "lot_id": lot_id}, {"_id": 0}
    ).sort("amount", 1).limit(1).to_list(1)
    return best[0]["amount"] if best else fallback

def _validate_bid_amount(amount: float, best: float, min_decrement: float) -> None:
    if amount <= 0:
        raise HTTPException(400, "Amount must be positive")
    required_max = best - min_decrement
    if amount > required_max:
        raise HTTPException(
            400,
            f"Bid must be ≤ {required_max} (current best {best}, min decrement {min_decrement})",
        )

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

    best_amt = await _current_best_amount(event_id, body.lot_id, lot["starting_price"])
    min_decrement = _calc_min_decrement(best_amt, ev["bid_increment_type"], ev["bid_increment_value"])
    _validate_bid_amount(body.amount, best_amt, min_decrement)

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

    # Recompute best for the lot from authoritative source rather than blindly overwriting.
    new_best = await _current_best_amount(event_id, body.lot_id, lot["starting_price"])
    await db.events.update_one(
        {"id": event_id, "lots.id": body.lot_id},
        {"$set": {"lots.$.current_best": new_best}},
    )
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
