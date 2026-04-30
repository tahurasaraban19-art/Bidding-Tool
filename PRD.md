# Bidding Platform V3 — Product Requirements Document

**Document type:** Engineering-grade PRD (build-from-scratch reusable)
**Version:** 1.0
**Last updated:** 2026-01-26
**Status:** Production-ready (75/75 e2e tests passing)
**Target reader:** Senior full-stack engineer who needs to rebuild or extend this product.

---

## 1. Executive Summary

Bidding Platform V3 is a controlled, multi-tenant, dual-auction platform for enterprise sourcing teams. It supports **reverse auctions** (procurement, lowest qualifying bid wins) and **forward auctions** (sales, highest bid wins), with strong governance (segregation-of-duties approvals, override workflow with reason capture), real-time bidding (WebSockets), CFO-grade savings analytics, anti-gaming controls, immutable tamper-evident audit log, and integrations with Stripe (subscriptions), Google (SSO), and outbound webhooks (ERP/CRM).

### 1.1 Goals
- Run high-stakes sourcing events (RFQ/RFP/Auction) with governance and transparency.
- Quantify procurement value with board-ready reports (savings %, override rate, supplier scorecards).
- Be **defensible in audit** — every material action has an immutable, hash-chained trail.
- Be **integration-ready** for ERP/CRM/finance via signed webhooks and CSV/PDF exports.

### 1.2 Non-goals (V3)
- No native mobile app (web responsive only).
- No on-prem/self-hosted deployment in V3.
- No AI-powered auto-scoring (multi-attribute uses simple weighted scoring).
- No native supplier discovery / RFI catalogue (V4).

### 1.3 Success metrics
| Metric | Target |
|---|---|
| Avg savings % per reverse event | ≥ 8% |
| Override rate on awards | ≤ 15% (signal of supplier-fit alignment) |
| Live-bidding latency (bid → broadcast) | < 1 s p95 |
| Audit-log integrity verification time | < 5 s for 10k entries |
| Time-to-first-event for new buyer | < 30 min |

---

## 2. Personas & User Roles

### 2.1 Buyer organisation (one per `tenant_id`)
| Role | Capabilities |
|---|---|
| `buyer_admin` | All buyer capabilities + supplier moderation. May approve own events only via `platform_admin`. |
| `buyer_creator` | Create/edit draft events, submit for review. |
| `buyer_reviewer` | View submitted events, leave comments (V4). |
| `buyer_approver` | Approve submitted events; decide override proposals. SoD-blocked from own. |
| `buyer_observer` | Read-only access to events and analytics. |

### 2.2 Supplier company
| Role | Capabilities |
|---|---|
| `supplier_admin` | Manage supplier profile, upload certifications, place bids. |
| `supplier_bidder` | Place bids only (no profile edits). |

### 2.3 Platform
| Role | Capabilities |
|---|---|
| `platform_admin` | All capabilities; bypasses tenant filters & SoD on approval. |

---

## 3. Glossary

- **Event** — A sourcing event with a defined scope, lifecycle (draft → … → awarded), and one or more lots.
- **Lot** — A line item in an event with quantity, UoM, starting price, optional reserve price.
- **Bid** — A supplier-submitted price (and optional lead time / quality score) on a lot.
- **Award** — The final assignment of a winner per lot, computed automatically and optionally overridden.
- **Override** — A buyer-proposed change of auto-winner with a written reason, decided by an independent approver.
- **Anti-snipe** — Auto-extension of `ends_at` when a bid arrives within a configured trigger window.
- **Savings** — `baseline - final` for reverse; `final - baseline` (uplift) for forward.
- **Tamper-evident audit** — Each log entry is `sha256(canonical_json + prev_hash)`.

---

## 4. Tech Stack

### 4.1 Backend
- **Framework:** FastAPI (Python 3.11)
- **DB driver:** Motor (async MongoDB)
- **Auth:** PyJWT + bcrypt (httpOnly + Secure + SameSite=None cookie)
- **HTTP client:** httpx (for outbound webhooks, Emergent OAuth)
- **WebSockets:** Native FastAPI/Starlette
- **Stripe:** `emergentintegrations.payments.stripe.checkout.StripeCheckout`
- **Linting:** ruff

### 4.2 Frontend
- **Framework:** React 19 + React Router v6
- **Build:** CRA via CRACO (jsconfig path aliases `@/*`)
- **Styling:** Tailwind CSS + shadcn/ui primitives + lucide-react icons
- **HTTP:** axios (with `withCredentials: true`)
- **Charts:** Recharts
- **Linting:** ESLint

### 4.3 Datastore
- **Primary:** MongoDB (collections listed in §6).
- **Local files:** `/app/uploads/` for supplier documents (V3); migrate to S3/GCS for V4.

### 4.4 Deployment
- Emergent native (Kubernetes-managed). Two supervised processes: `backend` (uvicorn :8001), `frontend` (CRA dev server :3000).
- Ingress proxies `/api/*` to backend, all other paths to frontend. WebSockets at `/api/ws/*`.

---

## 5. Architecture Overview

```
┌──────────────────────┐       ┌───────────────────────────────┐
│  React SPA           │ HTTPS │  FastAPI (uvicorn)            │
│  - Auth context      │──────▶│  - REST /api/*                │
│  - Live WS subscriber│  WSS  │  - WS  /api/ws/events/{id}    │
│  - Recharts          │──────▶│  - Background webhook fanout  │
└──────────────────────┘       │  - Stripe SDK                 │
                               │  - Audit hash chain           │
                               └────────────┬──────────────────┘
                                            │ Motor (async)
                                            ▼
                                 ┌──────────────────────┐
                                 │  MongoDB             │
                                 │  - users, tenants    │
                                 │  - events, bids      │
                                 │  - audit_logs (chain)│
                                 │  - payment_txns      │
                                 │  - webhook_subs      │
                                 │  - bid_events (IP)   │
                                 │  - mfa_otps, docs    │
                                 └──────────────────────┘
```

### 5.1 Cross-cutting concerns
- **Multi-tenancy:** every `event`, `webhook_subscription`, `tenant`, `audit_log` (when entity is a tenant resource) carries `tenant_id`. Buyer queries are tenant-scoped; `platform_admin` bypasses.
- **Cookie-only auth:** the only client-side state is the user object; the JWT lives in an httpOnly cookie.
- **Background tasks:** `asyncio.create_task` is used to fire webhooks (best-effort, non-blocking).
- **Idempotency:** Stripe status polling, override decision, and seed routines are all idempotent.

---

## 6. Data Model

All IDs are UUID v4 strings. All timestamps are ISO-8601 UTC.

### 6.1 `users`
```jsonc
{
  "id": "uuid",
  "email": "string (lowercased, unique)",
  "password_hash": "bcrypt | empty when auth_provider=google",
  "name": "string",
  "role": "platform_admin | buyer_admin | buyer_creator | buyer_reviewer | buyer_approver | buyer_observer | supplier_admin | supplier_bidder",
  "company_name": "string",
  "tenant_id": "uuid | null",            // buyers only
  "supplier_company_id": "uuid | null",  // suppliers only
  "auth_provider": "local | google",
  "mfa_enabled": "bool",
  "created_at": "iso8601"
}
```

### 6.2 `tenants` (buyer organisations)
```jsonc
{
  "id": "uuid",
  "name": "string",
  "subscription_status": "free | active | past_due",
  "plan_id": "buyer_pro | buyer_enterprise | null",
  "subscription_updated_at": "iso8601 | null",
  "created_at": "iso8601"
}
```

### 6.3 `supplier_companies`
```jsonc
{
  "id": "uuid",
  "name": "string",
  "categories": ["string"],
  "service_areas": ["string"],   // e.g. ["US", "EU"]
  "status": "pending | approved | rejected",
  "description": "string",
  "created_at": "iso8601"
}
```

### 6.4 `events`
```jsonc
{
  "id": "uuid",
  "tenant_id": "uuid",
  "title": "string",
  "description": "string",
  "auction_type": "reverse | forward",
  "currency": "ISO 4217",
  "bid_increment_type": "fixed | percentage | none",
  "bid_increment_value": "float",
  "tie_breaker": "earliest | lead_time | none",
  "starts_at": "iso8601",
  "ends_at": "iso8601",
  "duration_minutes": "int",

  // Anti-snipe
  "extension_enabled": "bool",
  "extension_trigger_seconds": "int",
  "extension_seconds": "int",
  "extensions_count": "int (default 0)",

  // Multi-attribute scoring
  "criteria_enabled": "bool",
  "weight_price": "float",
  "weight_lead_time": "float",
  "weight_quality": "float",

  "lots": [{
    "id": "uuid",
    "name": "string",
    "description": "string",
    "quantity": "float",
    "uom": "string",
    "starting_price": "float",
    "reserve_price": "float | null",
    "current_best": "float | null"
  }],

  "invited_supplier_company_ids": ["uuid"],
  "status": "draft | submitted | approved | live | closed | awarded | cancelled",
  "created_by": "uuid",
  "created_by_name": "string",
  "created_at": "iso8601",
  "submitted_at": "iso8601 | null",
  "approved_at": "iso8601 | null",
  "approved_by": "uuid | null",
  "launched_at": "iso8601 | null",
  "closed_at": "iso8601 | null",
  "awarded_at": "iso8601 | null",

  "award": {
    "decided_by": "uuid",
    "decided_at": "iso8601",
    "criteria_enabled": "bool",
    "lots": [{
      "lot_id": "uuid",
      "lot_name": "string",
      "winner_supplier_company_id": "uuid | null",
      "winning_amount": "float | null",
      "winning_bid_id": "uuid | null",
      "total_bids": "int",
      "auto_winner_supplier_company_id": "uuid | null",
      "auto_winner_amount": "float | null",
      "override": null /* or */ {
        "id": "uuid",
        "proposed_winner_supplier_company_id": "uuid",
        "proposed_amount": "float",
        "proposed_bid_id": "uuid",
        "reason": "string (≥10 chars, trimmed)",
        "proposed_by": "uuid",
        "proposed_by_name": "string",
        "proposed_at": "iso8601",
        "decision": "pending | approved | rejected",
        "decided_by": "uuid | null",
        "decided_by_name": "string | null",
        "decided_at": "iso8601 | null",
        "note": "string",
        "variance_amount": "float",
        "variance_pct": "float | null"
      }
    }]
  } | null
}
```

### 6.5 `bids`
```jsonc
{
  "id": "uuid",
  "event_id": "uuid",
  "lot_id": "uuid",
  "supplier_company_id": "uuid",
  "supplier_user_id": "uuid",
  "amount": "float",
  "lead_time_days": "int | null",
  "quality_score": "float (0-100) | null",
  "client_ip": "string",
  "created_at": "iso8601"
}
```
Index: `[("event_id", 1), ("lot_id", 1), ("amount", 1)]`.

### 6.6 `audit_logs` (tamper-evident chain)
```jsonc
{
  "id": "uuid",
  "tenant_id": "uuid | null",   // resolved from entity when entity_type='event'
  "actor_id": "uuid",
  "actor_email": "string",
  "action": "string (e.g. event.create, bid.place, override.proposed)",
  "entity_type": "event | bid | supplier_company | user",
  "entity_id": "uuid",
  "payload": "object",
  "created_at": "iso8601",
  "prev_hash": "hex(sha256) | '0'*64 for genesis",
  "hash": "hex(sha256(canonical_json))"
}
```

`canonical_json` is `json.dumps({...everything except hash...}, sort_keys=True, default=str)`.

### 6.7 `bid_events` (anti-gaming)
```jsonc
{
  "_id": "objectid",
  "supplier_company_id": "uuid",
  "event_id": "uuid",
  "ip": "string",
  "ts": "datetime"
}
```
Indexes: `[("ts", -1)]`, `[("supplier_company_id", 1), ("event_id", 1), ("ts", -1)]`.

### 6.8 `webhook_subscriptions`
```jsonc
{
  "id": "uuid",
  "tenant_id": "uuid",
  "url": "https://...",
  "event_filter": ["event.awarded", "bid.place"] | null,  // null = all
  "active": "bool",
  "created_at": "iso8601",
  "created_by": "uuid"
}
```

### 6.9 `payment_transactions`
```jsonc
{
  "id": "uuid",
  "session_id": "string (unique)",
  "user_id": "uuid",
  "tenant_id": "uuid",
  "plan_id": "buyer_pro | buyer_enterprise",
  "amount": "float",
  "currency": "string",
  "payment_status": "initiated | paid | unpaid | unknown",
  "status": "pending | open | complete | expired | unknown",
  "metadata": "object",
  "last_event": "string",
  "created_at": "iso8601",
  "updated_at": "iso8601"
}
```

### 6.10 `mfa_otps`
```jsonc
{
  "email": "string (indexed)",
  "code": "string (6 digits)",
  "expires_at": "iso8601",
  "consumed": "bool",
  "created_at": "iso8601"
}
```

### 6.11 `supplier_documents`
```jsonc
{
  "id": "uuid",
  "supplier_company_id": "uuid",
  "original_name": "string",
  "stored_name": "uuid+ext",
  "size": "int (≤ 8MB)",
  "content_type": "string",
  "uploaded_at": "iso8601",
  "uploaded_by": "uuid"
}
```

---

## 7. API Specification

All routes are prefixed with `/api`. Auth via httpOnly cookie `access_token` set on login/register/google-session. Errors follow `{"detail": "..."}` shape.

### 7.1 Auth
| Method | Path | Body | Roles | Notes |
|---|---|---|---|---|
| POST | `/auth/register` | `{email, password, name, role: buyer_admin\|supplier_admin, company_name, categories?, service_areas?}` | public | Creates tenant (buyer) or supplier_company (supplier) and sets cookie. |
| POST | `/auth/login` | `{email, password}` | public | Sets cookie. |
| POST | `/auth/logout` | — | any | Clears cookie. |
| GET | `/auth/me` | — | any | Returns current user. |
| POST | `/auth/google/session` | `{session_id, role?, company_name?}` | public | Exchanges Emergent OAuth `session_id` for an account; provisions on first call. |
| POST | `/auth/mfa/setup` | `{email}` | self | Issues a 6-digit OTP, valid 5 min. Returns `dev_code` when `ENV != production`. |
| POST | `/auth/mfa/verify` | `{email, code}` | self | Sets `mfa_enabled=true` on success. |

### 7.2 Suppliers
| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/suppliers` | any | Lists supplier companies. |
| GET | `/suppliers/me` | supplier | Own profile. |
| PATCH | `/suppliers/me` | supplier | Update name/description/categories/areas. |
| POST | `/suppliers/{id}/status` | platform_admin / buyer_admin / buyer_approver | `{status, reason?}`. |
| POST | `/suppliers/me/documents` (multipart) | supplier | ≤ 8 MB. |
| GET | `/suppliers/me/documents` | supplier | Lists own docs. |
| DELETE | `/suppliers/me/documents/{doc_id}` | supplier | Owner-only. |
| GET | `/suppliers/documents/{doc_id}` | buyer + admin + owning supplier | Streams file. |

### 7.3 Events & Bids
| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/events` | buyer | Creates draft. |
| GET | `/events` | any | Buyers see tenant; suppliers see only invited live/closed/awarded. |
| GET | `/events/{id}` | any | Suppliers blocked from draft/submitted/approved. |
| PATCH | `/events/{id}` | buyer | Editable only when `status=draft`. |
| POST | `/events/{id}/submit` | buyer | draft → submitted. |
| POST | `/events/{id}/approve` | buyer_approver / buyer_admin / platform_admin | submitted → approved. **SoD: same user cannot approve own event** unless platform_admin. |
| POST | `/events/{id}/launch` | buyer | approved → live. |
| POST | `/events/{id}/close` | buyer | live → closed. |
| POST | `/events/{id}/award` | buyer_approver / buyer_admin / platform_admin | closed → awarded. Picks winner per lot via `_pick_winner` (legacy lowest/highest, or composite multi-attribute). |
| POST | `/events/{id}/override/propose` | buyer | `{lot_id, proposed_winner_supplier_company_id, reason ≥10 chars}`. |
| POST | `/events/{id}/override/decide` | buyer_approver / buyer_admin / platform_admin | `{lot_id, decision: approved\|rejected, note?}`. **SoD: proposer cannot decide.** |
| POST | `/events/{id}/bids` | supplier | `{lot_id, amount, lead_time_days?, quality_score?}`. Validates increment, anti-snipe trigger, velocity. Broadcasts WS. |
| GET | `/events/{id}/bids` | any | Leaderboards per lot. Buyers see masked codes during live, revealed after close. Suppliers see only their own as `mine: true`. |
| GET | `/events/{id}/award-document.html?print=0\|1` | any | Print-friendly Award Order HTML. |

### 7.4 Savings & Analytics
| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/savings/summary` | buyer | Returns totals + by_quarter + by_type + per-event. `avg_savings_pct` is **value-weighted** (`total_savings / total_baseline * 100`). |
| GET | `/savings/quarterly-report.csv?quarter=2026-Q1` | buyer | Streamed CSV. |
| GET | `/analytics/savings-targets` | buyer | Per-quarter target = 10% baseline, traffic-light status. |
| GET | `/analytics/supplier-scorecards` | buyer | Per-supplier invitations/wins/win-rate/$won. |
| GET | `/analytics/override-rate` | buyer | Per-tenant approved overrides / total awarded lots. |

### 7.5 Audit
| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/audit-logs` | buyer / admin | Sorted desc, limit 500. |
| GET | `/audit-logs.csv` | buyer / admin | CSV export. |

### 7.6 Anti-gaming
| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/anti-gaming/summary` | buyer | Shared-IP clusters + top bidders 30d. |

### 7.7 Integrations
| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/webhooks` | buyer | Lists tenant subscriptions. |
| POST | `/webhooks` | buyer | `{url, event_filter?}`. |
| DELETE | `/webhooks/{id}` | buyer | Tenant-scoped. |
| GET | `/billing/plans` | any | Static plan list. |
| POST | `/billing/checkout` | buyer | `{plan_id, origin_url}` → `{url, session_id}`. |
| GET | `/billing/checkout/status/{session_id}` | any | Idempotent: only updates tenant subscription on first paid transition. Returns last-known on upstream failure (no 500). |
| POST | `/webhook/stripe` | public | Stripe-signed; updates `payment_transactions`. |

### 7.8 Realtime
| Path | Description |
|---|---|
| `WSS /api/ws/events/{event_id}` | Server-push of `{type: bid\|extended\|awarded\|ping}`. Client never sends; ping every 30s. |

### 7.9 Stats / Health
| Method | Path | Description |
|---|---|---|
| GET | `/` | Health: `{app, status: "ok"}`. |
| GET | `/stats` | Role-scoped dashboard counters. |

---

## 8. Business Rules

### 8.1 Bid validation (reverse)
```
new_bid <= current_best - min_decrement
min_decrement =
  fixed:      bid_increment_value
  percentage: current_best * (bid_increment_value / 100)
  none:       0
```
Forward auctions invert: `new_bid >= current_best + min_increment`.

### 8.2 Anti-snipe extension
Triggered inside `place_bid` after a successful insert:
```
seconds_left = ends_at - now
if extension_enabled AND seconds_left <= extension_trigger_seconds:
    ends_at += extension_seconds
    extensions_count += 1
    audit('event.extended')
    ws.broadcast({type:'extended', ends_at})
```

### 8.3 Award winner selection
- `criteria_enabled = false` → lowest `amount` (reverse) or highest (forward), tiebreak by `created_at` ascending.
- `criteria_enabled = true` → max composite score:
```
ref_price = max(amount across all bids on this lot) or 1
ref_lead  = max(lead_time_days across all bids) or 0
score = w_price * (ref_price - amount)/ref_price                   // for reverse
      + w_lead  * (ref_lead - lead_time_days)/ref_lead
      + w_quality * (quality_score / 100)
// for forward: price component flips sign
```

### 8.4 Override governance
- Override may only be proposed on `awarded` events.
- Reason must be `>= 10 non-whitespace characters` (trimmed before persist).
- Proposed supplier must have at least one bid on the lot.
- An approved override must not exist on the lot already.
- `decided_by != proposed_by` (SoD), unless `platform_admin`.
- On approval, `winner_supplier_company_id` and `winning_amount` are updated.

### 8.5 SoD on event approval
A user cannot approve an event they created (`created_by == user.id`) unless `platform_admin`.

### 8.6 Anti-gaming velocity
`>= 8 bids in last 10 seconds` from the same `supplier_company_id` on the same `event_id` → HTTP `429`.

### 8.7 Audit chain integrity
A consumer can validate the chain by recomputing `sha256(canonical_json)` and comparing to stored `hash`. Any mismatch indicates tampering.

### 8.8 Multi-tenant audit visibility
When `entity_type == 'event'`, the audit entry's `tenant_id` is taken from the event's `tenant_id`, regardless of actor (supplier, platform_admin). This guarantees buyers see the full lifecycle of their events.

### 8.9 Savings math
- Per lot: `baseline = starting_price * quantity`, `final = winning_amount * quantity`.
- Per event: `savings = sum(baseline) - sum(final)` (reverse) or `sum(final) - sum(baseline)` (forward).
- Tenant-wide weighted % = `total_savings / total_baseline * 100`.

---

## 9. UI / UX Specification

### 9.1 Aesthetic
Swiss/high-contrast enterprise. Sharp edges (no border-radius), generous spacing, 3 typefaces:
- **Display:** Chivo (headings)
- **Body:** IBM Plex Sans
- **Mono / numeric:** JetBrains Mono (all bid amounts, KPIs, IDs, timestamps)

Primary blue `#1d4ed8`, success `#16a34a`, warning `#b45309`, destructive `#be123c`. Light theme only in V3.

### 9.2 Navigation (sidebar, role-aware)
- **Buyer:** Dashboard · Events · New Event · Savings · Analytics · Suppliers · Anti-gaming · Webhooks · Pricing · Audit Log · MFA
- **Supplier:** Dashboard · Events · Company Profile · MFA
- **Admin:** Dashboard · Events · Suppliers · Audit Log · MFA

### 9.3 Pages (frontend file ↔ route)
| Route | File | Purpose |
|---|---|---|
| `/login` | `pages/Login.jsx` | Email/password + Google sign-in + 4 quick-fill test logins. |
| `/register` | `pages/Register.jsx` | Two role cards (Buyer / Supplier). |
| `/auth/callback` | `pages/AuthCallback.jsx` | Handles `#session_id=…` from Emergent OAuth, calls `/auth/google/session`. |
| `/dashboard` | `pages/Dashboard.jsx` | Role-aware KPIs + pipeline + recent events. |
| `/events` | `pages/Events.jsx` | Tabbed filter (all/draft/submitted/…) + search. |
| `/events/new` | `pages/EventNew.jsx` | 5-step wizard: Basics (incl. reverse/forward) → Lots → Rules (incl. anti-snipe + multi-attribute weights) → Suppliers → Review. |
| `/events/:id` | `pages/EventDetail.jsx` | Lifecycle action bar + live banner + countdown + per-lot panels (with bid form for suppliers, leaderboard, override controls when awarded). Decomposed into `event-detail/{Countdown,LotPanel,BidForm,Leaderboard,OverrideDialog,useEventData,eventActions}`. |
| `/suppliers` | `pages/Suppliers.jsx` | Buyer view: approve/reject. |
| `/supplier-profile` | `pages/SupplierProfile.jsx` | Edit name/desc/categories/areas + document upload. |
| `/savings` | `pages/Savings.jsx` | KPI tiles + by-quarter bar chart + by-type breakdown + events table + CSV / CFO-report buttons. |
| `/savings/report` | `pages/SavingsReport.jsx` | Print-friendly CFO report (auto `window.print()`). Renders OUTSIDE the Layout wrapper (`ProtectedRaw`). |
| `/analytics` | `pages/AdvancedAnalytics.jsx` | Savings-target tracker + supplier scorecards + override-rate KPI. |
| `/anti-gaming` | `pages/AntiGaming.jsx` | Shared-IP clusters + top-30d bidders. |
| `/webhooks` | `pages/Webhooks.jsx` | Create/list/delete subscriptions. |
| `/pricing` | `pages/Pricing.jsx` | Buyer Pro / Enterprise → Stripe Checkout. |
| `/billing/success?session_id=…` | `pages/BillingSuccess.jsx` | Polls status; updates tenant subscription. |
| `/mfa` | `pages/MfaSetup.jsx` | Email-OTP setup (shows dev_code in non-prod). |
| `/audit` | `pages/Audit.jsx` | Searchable timeline + CSV export. |

### 9.4 Test IDs (mandatory)
Every interactive element exposes a `data-testid` (kebab-case, function-based). Examples: `login-submit-button`, `nav-savings`, `bid-amount-0`, `submit-bid-0`, `propose-override-{lot_id}`, `export-csv-btn`, `print-report-btn`.

### 9.5 Realtime UX
On `live` events the EventDetail subscribes to WSS and the leaderboard pulses (`bid-pulse` CSS animation, 1.2s) when `current_best` changes. Polling every 2.5s as fallback.

---

## 10. Authentication & Authorization

### 10.1 JWT cookie
- Issued on `/auth/login`, `/auth/register`, `/auth/google/session`.
- HS256, payload: `{sub, email, role, exp (12h), type:"access"}`.
- Cookie attrs: `httpOnly`, `Secure`, `SameSite=None`, `path=/`, `max_age=12h`.
- `withCredentials: true` on axios.

### 10.2 RBAC dependency factory
- `require_buyer()` — buyer role family or `platform_admin`.
- `require_supplier()` — supplier role family.
- `require_role(*roles)` — explicit allowlist (with `platform_admin` bypass).

### 10.3 Emergent Google flow
1. Frontend redirect: `https://auth.emergentagent.com/?redirect=${origin}/auth/callback`.
   **Hardcoding the redirect or adding fallbacks BREAKS the flow.**
2. Provider returns to `/auth/callback#session_id=…`.
3. `AuthContext` detects `session_id=` in hash and skips `/auth/me` once.
4. Frontend posts `session_id` to `/auth/google/session`. Backend calls `https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data` with `X-Session-ID`. On 200, provisions or finds the user, sets cookie.

### 10.4 MFA
Email OTP: 6-digit numeric, 5-min TTL, single-use. Delivery is currently **stubbed via `logger.info`**; swap `_send_otp_stub` for SendGrid/Resend when keys are available. `dev_code` is returned in API response only when `ENV != "production"`.

---

## 11. External Integrations

### 11.1 Stripe (subscriptions)
- SDK: `emergentintegrations.payments.stripe.checkout.StripeCheckout`.
- Plans: `buyer_pro` ($199/mo), `buyer_enterprise` ($999/mo). Metadata fields: `plan_id`, `tenant_id`, `user_id`.
- Webhook URL is computed from request `base_url + /api/webhook/stripe`.
- Status polling is **idempotent**: only the first paid transition flips tenant subscription.
- On upstream failure, `/billing/checkout/status/{id}` returns last-known state with `error: upstream_unavailable` (graceful, no 500).

### 11.2 Outbound webhooks
- POST JSON `{action, payload, ts}`.
- Header `X-BiddingPlatform-Signature: sha256=<hex>` where `hex = HMAC-SHA256(WEBHOOK_SECRET, body)`.
- Subscriber may filter by action (e.g. only `event.awarded`).
- Best-effort: `httpx.AsyncClient(timeout=5)`; failures logged but never block.

### 11.3 Emergent Google Auth
See §10.3. The redirect URL must be derived from `window.location.origin`.

---

## 12. Non-functional Requirements

### 12.1 Performance
- p95 bid placement < 250 ms (local DB).
- p95 leaderboard fetch < 150 ms (lots ≤ 50, bids ≤ 2k).
- WS broadcast on bid < 1 s end-to-end.
- DB queries on hot endpoints use **field projections** (savings_summary, supplier_scorecards, override_rate).

### 12.2 Security
- bcrypt password hashing.
- httpOnly, Secure, SameSite=None cookies.
- JWT secret ≥ 64 hex chars.
- No client-side token storage.
- HMAC-signed outbound webhooks.
- Tamper-evident audit chain.
- File upload type/size limits (8 MB).

### 12.3 Compliance & audit
- Every material action (`event.create`, `bid.place`, `override.proposed`, `override.approved`, `event.extended`, `mfa.enabled`, …) is audited.
- Audit entries cannot be edited or deleted (no API exposes mutate).
- Audit logs are 7-year retention compatible (TTL not enforced; archive externally if needed).

### 12.4 Reliability
- Idempotent state transitions (Stripe status, override decision, seed routine).
- WebSocket polling fallback (2.5 s).
- Background tasks isolated via `asyncio.create_task`.

### 12.5 Observability
- All silent catches replaced with prefixed `logger.*` (frontend has env-guarded `logger` util that no-ops in production).
- Backend uses Python `logging` configured at INFO level.

---

## 13. Environment Variables

### 13.1 Backend `/app/backend/.env`
```
MONGO_URL="mongodb://localhost:27017"
DB_NAME="bidding_platform"
CORS_ORIGINS="*"                       # tighten to comma list in production
JWT_SECRET="<64+ hex chars>"
ADMIN_EMAIL="admin@biddingplatform.com"
ADMIN_PASSWORD="Admin@123"             # rotate in production
STRIPE_API_KEY="sk_test_emergent"
FRONTEND_URL="https://<app>.preview.emergentagent.com"
WEBHOOK_SECRET="<random 32-byte hex>"
ENV="production"                       # MUST set to suppress MFA dev_code
```

### 13.2 Frontend `/app/frontend/.env`
```
REACT_APP_BACKEND_URL="https://<app>.preview.emergentagent.com"
WDS_SOCKET_PORT=443                    # for HMR over HTTPS
```

---

## 14. Build Phases

### Phase 1 — Core MVP (reverse auction)
Auth (JWT cookie), multi-tenant, supplier qualification, event lifecycle (draft → … → awarded), invite-only reverse with masked bidding, auto-award lowest, audit log, role-scoped dashboards.

### Phase 2 — Governance & forward + Savings
Forward auctions, override governance with SoD + reason, anti-snipe extension, savings dashboard with CFO-grade quarterly report, CSV exports (savings, audit), Award Document download, cross-tenant audit visibility fix, value-weighted savings %.

### Phase 3 — Enterprise, compliance & integrations
Emergent Google sign-in, MFA Email OTP (stub), Stripe Checkout, outbound webhooks (HMAC-SHA256), WebSocket realtime, document upload, multi-attribute scoring, anti-gaming controls (IP + velocity + collusion analytics), advanced analytics (savings target tracker, supplier scorecards, override-rate KPI), tamper-evident audit (hash chain).

### V4 backlog (not built)
- Sealed-bid mode
- Full SAML/OIDC enterprise SSO
- TOTP authenticator app
- Stripe Connect supplier payouts
- Object-storage migration for `/uploads/`
- Elasticsearch-powered audit search
- WORM audit archival
- Email channel (SendGrid/Resend) for MFA + CFO weekly digest
- Native mobile apps
- AI auto-scoring of multi-attribute bids
- Supplier RFI catalogue / discovery

---

## 15. Testing Strategy

### 15.1 Backend (pytest)
- `tests/test_bidding_platform.py` — Phase 1 (auth, suppliers, lifecycle, SoD, bid validation, masking, award, audit, stats).
- `tests/test_cookie_auth.py` — Cookie-only regression.
- `tests/test_phase2.py` — Forward, anti-snipe, override (incl. SoD), savings math, CSVs, award doc, cross-tenant audit.
- `tests/test_phase3.py` — Multi-attribute scoring, anti-gaming, tamper-evident audit, MFA, Stripe, webhooks, WebSocket, advanced analytics.

Run: `cd /app/backend && REACT_APP_BACKEND_URL=$(grep ^REACT_APP_BACKEND_URL /app/frontend/.env | cut -d= -f2) pytest tests/ --asyncio-mode=auto`

Target: **75/75 passing** (current state).

### 15.2 Frontend
- ESLint clean (`mcp_lint_javascript /app/frontend/src`).
- Smoke via Playwright: login, navigate, create event, place bid, propose override, view savings, click CSV.

### 15.3 Acceptance criteria
- All 75 backend e2e tests green.
- ESLint + ruff clean.
- Deployment health check returns PASS.
- Manual UAT: 1 reverse + 1 forward auction completed end-to-end with override flow and CFO CSV downloaded.

---

## 16. Deployment

### 16.1 Process model (supervisor)
- `backend` — `uvicorn server:app --host 0.0.0.0 --port 8001` (auto-reload OFF in prod).
- `frontend` — `yarn start` (CRA dev server) for preview; production should use `yarn build` + a static server (V4 task).

### 16.2 Routing
Ingress: `/api/*` → backend:8001 (HTTP **and** WebSocket), all other → frontend:3000.

### 16.3 Pre-deploy checklist
1. `CORS_ORIGINS` set to explicit allowlist (not `*`).
2. `ENV=production` so MFA does not return `dev_code`.
3. `JWT_SECRET` and `WEBHOOK_SECRET` rotated to strong random values.
4. `ADMIN_PASSWORD` changed.
5. `/app/uploads/` migrated to object storage (or container persistence accepted).
6. Stripe webhook endpoint registered (the Emergent SDK does this automatically with the dynamic webhook URL).

### 16.4 Health check
`GET /api/` returns `{"app": "Bidding Platform V3", "status": "ok"}`.

---

## 17. Repository Layout

```
/app
├── backend/
│   ├── server.py              # All routes + business logic
│   ├── requirements.txt
│   ├── .env
│   └── tests/
│       ├── test_bidding_platform.py
│       ├── test_cookie_auth.py
│       ├── test_phase2.py
│       └── test_phase3.py
├── frontend/
│   ├── package.json
│   ├── craco.config.js
│   ├── tailwind.config.js
│   ├── jsconfig.json
│   ├── components.json
│   ├── .env
│   ├── public/index.html
│   └── src/
│       ├── App.js
│       ├── App.css
│       ├── index.js
│       ├── index.css
│       ├── components/
│       │   ├── Layout.jsx
│       │   └── ui/                 # shadcn primitives (50+ files)
│       ├── contexts/
│       │   └── AuthContext.jsx
│       ├── hooks/
│       │   └── use-toast.js
│       ├── lib/
│       │   ├── api.js
│       │   ├── logger.js
│       │   └── utils.js
│       └── pages/
│           ├── Login.jsx
│           ├── Register.jsx
│           ├── AuthCallback.jsx
│           ├── Dashboard.jsx
│           ├── Events.jsx
│           ├── EventNew.jsx
│           ├── EventDetail.jsx
│           ├── event-detail/
│           │   ├── Countdown.jsx
│           │   ├── BidForm.jsx
│           │   ├── Leaderboard.jsx
│           │   ├── LotPanel.jsx
│           │   ├── OverrideDialog.jsx
│           │   ├── useEventData.js
│           │   └── eventActions.js
│           ├── Suppliers.jsx
│           ├── SupplierProfile.jsx
│           ├── Audit.jsx
│           ├── Savings.jsx
│           ├── SavingsReport.jsx
│           ├── AdvancedAnalytics.jsx
│           ├── AntiGaming.jsx
│           ├── Webhooks.jsx
│           ├── Pricing.jsx
│           ├── BillingSuccess.jsx
│           └── MfaSetup.jsx
├── memory/
│   ├── PRD.md                 # working notes (this PRD is the formal spec)
│   └── test_credentials.md
├── uploads/                   # supplier docs (gitignore in prod)
└── PRD.md                     # ← this file
```

---

## 18. Reference Implementation Notes

### 18.1 Critical helpers (backend)
- `_calc_min_step` / `_validate_bid_amount` — bid validation (forward-aware).
- `_current_best_amount` — sort direction by auction type.
- `_maybe_extend_event` — anti-snipe.
- `_pick_winner` / `_bid_score` — multi-attribute scoring.
- `_validate_override_proposal_basics` / `_build_override_doc` — governance.
- `_compute_event_savings` / `_accumulate_savings_buckets` — savings.
- `_render_award_doc_html` / `_award_doc_row` — Award Order template.
- `_fire_webhooks` / `_record_bid_event` / `_check_bid_velocity` — integrations & anti-gaming.
- `WSManager.broadcast` — realtime fanout.

### 18.2 Frontend hook
`useEventData(id)` returns `{ev, bids, err, busy, pulse, load, transition, submitBid}`. Internally:
- Subscribes to `wss://.../api/ws/events/{id}` while `status==='live'`.
- Falls back to `setInterval(load, 2500)` always.
- Pulses lots whose `current_best` changed since the last fetch (in-memory `prevBestRef`).

### 18.3 Seed data (idempotent)
On startup:
- `platform_admin` from `ADMIN_EMAIL`/`ADMIN_PASSWORD`.
- `buyer_admin` Acme Corp + tenant.
- 2 approved supplier companies: Globex (IT Hardware), Initech (IT Services).

---

## 19. Definition of Done

A feature is **done** when:
1. Backend route(s) exist with proper RBAC & validation.
2. Pydantic models cover all input fields.
3. MongoDB queries use projections; unique indexes are defined.
4. Audit log entry is emitted for every state change.
5. Frontend page or section consumes the API with `withCredentials`.
6. Every interactive element has a `data-testid`.
7. ESLint + ruff clean.
8. Pytest e2e covers happy path + at least one negative case + RBAC.
9. PRD §7 (API spec) and §6 (data model) updated.

---

## 20. Open Questions & Assumptions

1. **Object storage migration.** V3 uses local disk for supplier documents; deployment-platform persistence guarantees should drive the timing of the S3/GCS migration.
2. **Timezone display.** Backend stores UTC; frontend shows local. Add a tenant-level timezone preference in V4 if buyers need consistent regional display.
3. **Multi-currency reporting.** Savings are aggregated naively; if events span multiple currencies, V4 should add an FX-normalisation step.
4. **WebSocket scaling.** In-memory `WSManager` is per-process. Multi-replica deployments need Redis pub/sub or similar in V4.
5. **Email channel.** MFA OTP delivery is stubbed; choose SendGrid or Resend before going public.

---

*End of PRD — version 1.0. Pull requests should reference §-numbers (e.g. "implements §7.4 + §8.9").*
