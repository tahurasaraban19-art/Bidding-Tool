# Bidding Platform V3 — PRD

## Original Problem Statement
Build the Bidding Platform V3 from the provided developer kit. User asked the project be split into 3 phases using the default tech stack, starting with Phase 1.

## Tech Stack
- Backend: FastAPI (Python 3.11) + Motor (MongoDB) + PyJWT + bcrypt
- Frontend: React 19 + React Router + Tailwind + lucide-react + Axios
- DB: MongoDB (collections: users, tenants, supplier_companies, events, bids, audit_logs, webhook_subscriptions, **webhook_deliveries**, **email_log**, **break_glass_reveals**, supplier_documents)
- Auth: JWT in httpOnly cookie + Bearer-token fallback (localStorage)
- **Service layer (NEW Phase 4)**: `services/email_service.py` (console+resend), `services/storage_service.py` (local+s3), `services/webhook_dispatcher.py` (durable queue + retry worker)
- **Core layer (NEW Phase 4)**: `core/security.py` (jwt/bcrypt/cookies), `core/db.py` (mongo client) — foundation for incremental router-based modularization

## Personas / Roles
- `platform_admin` — full access, can bypass SoD on approval, **only role allowed to perform break-glass identity reveals**
- `buyer_admin` / `buyer_creator` / `buyer_reviewer` / `buyer_approver` / `buyer_observer`
- `supplier_admin` / `supplier_bidder`

## Core Requirements (static)
- Multi-tenant with `tenant_id` isolation (buyer side)
- Reverse + forward auctions with masked supplier identities during live, revealed after close
- Event state machine: draft → submitted → approved → live → closed → awarded
- Segregation of duties (cannot approve own event unless platform_admin)
- Bid increment rules (fixed / percentage / none) + tie-breaker
- Auto-award by lowest qualifying bid per lot
- Immutable, tamper-evident audit log of all material actions
- **Sourcing & Procurement Control Platform** positioning — enterprise + supplier are distinct account worlds.

## 4-Phase Roadmap

### Phase 1 — Core MVP (✅ DONE — 2026-01)
JWT auth, role+tenant claims, multi-tenant, supplier registration/qualification, 5-step event wizard, lifecycle SoD, live reverse-auction bidding, polling leaderboard with masked supplier IDs, auto-award by lowest bid, audit log.

### Phase 2 — Governance, Forward Auctions & Savings (✅ DONE — 2026-01)
Forward auctions, override governance (propose/decide), anti-snipe dynamic extension, **CFO-grade Savings Dashboard + quarterly report**, CSV exports, award document HTML.

### Phase 3 — Enterprise Features (✅ DONE — 2026-01)
MFA email OTP, Stripe billing checkout, **outbound webhooks (HMAC-signed)**, real-time WebSocket bidding, anti-gaming velocity & shared-IP signals, supplier document upload, tamper-evident audit chain (sha256), Google OAuth, advanced analytics (savings-targets, supplier-scorecards, override-rate).

### Phase 4 — Production Hardening & Vision Completion (✅ DONE — 2026-04-30)
Items shipped this session against the original product vision:**A. Production-grade infrastructure**
1. **Real MFA email delivery** via `EmailService` abstraction.
   - Providers: `console` (default, dev-safe) and `resend` (HTTP API).
   - Switching is purely env-driven (`EMAIL_PROVIDER`, `RESEND_API_KEY`, `EMAIL_FROM`).
   - Every send is recorded to `email_log` with provider, ok flag, message_id, and error for audit.
   - Templated OTP HTML+text email shipped (5-minute TTL).
2. **Durable cloud document storage** via `StorageService` abstraction.
   - Providers: `local` (default, /app/uploads) and `s3` (boto3, presigned URL downloads).
   - Documents schema now includes `storage_key`, `storage_provider`, `virus_scan_status` (placeholder for ClamAV/VirusTotal).
   - S3 mode returns 307 redirect to short-lived presigned URL; local mode streams.
3. **Webhook reliability**: replaced fire-and-forget with durable `webhook_deliveries` queue.
   - Exponential backoff + jitter: 30s → 2m → 10m → 1h → 6h → dead.
   - Background worker (`WebhookDispatcher`) drains pending rows every 10s.
   - HMAC-SHA256 signing preserved; new headers: `X-BiddingPlatform-Action`, `X-BiddingPlatform-Delivery`, `X-BiddingPlatform-Attempt`.
   - Observability: `GET /api/webhooks/stats`, `GET /api/webhooks/deliveries[?status_filter=...]`, `POST /api/webhooks/deliveries/{id}/retry`.
4. **Backend modular foundation** — `core/security.py`, `core/db.py`, `services/*` packages created so new code is route-agnostic and unit-testable. Existing route handlers in `server.py` left intact (75 tests still green); incremental migration is a follow-up refactor.

**B. Original vision / commercial features**
5. **Break-glass identity reveal** workflow — `POST /api/events/{id}/break-glass` (platform_admin only, ≥30 char justification, supplier identities returned, buyer admins emailed, persisted to `break_glass_reveals` and chained into the tamper-evident audit log).
6. **Collusion analytics dashboard** (frontend) — `GET /api/anti-gaming/collusion?days=N` returns shared-IP clusters, burst-velocity bidders (≥5 bids in 5s window), tight winning spreads (≤0.5%), and per-supplier risk scoreboard with low/medium/high level. Frontend page at `/anti-gaming` consumes these signals.
7. **Email log for platform admin** — `GET /api/admin/email-log` (admin-only) for forensic email audit.

**C. Tests**
- `tests/test_phase4.py` adds 8 cases covering email service, webhook reliability + observability + retry, storage abstraction round-trip, break-glass authz/validation, collusion endpoint shape.
- **Total 82 passing / 1 skipped** (skip is timing-dependent dispatcher backoff window).

**D. In-app User Manual & Help Center (added 2026-04-30)**
- New `/help` route (`pages/Help.jsx`) accessible to all authenticated users.
- 6 tabs: All / For buyers / For suppliers / For platform admin / FAQ / Glossary.
- Smart default tab — auto-scoped to the user's role on first visit.
- Live keyword search across sections, FAQs, and glossary.
- 16 step-by-step guides covering: getting started, event creation, lifecycle (submit/approve/launch), award + override governance, savings dashboard, advanced analytics, supplier qualification, anti-gaming/collusion, webhooks, billing, audit log, MFA, supplier onboarding, supplier bidding, supplier documents, break-glass, email log, security model.
- 8 FAQs and 10-term glossary covering key procurement concepts.
- "Help & Manual" link added to sidebar under a new "Support" section.

## What's Implemented (cumulative)
| Phase | Date | Tests |
|-------|------|-------|
| 1 | 2026-01 | 39 |
| 2 | 2026-01 | +19 |
| 3 | 2026-01 | +17 |
| **4** | **2026-04-30** | **+7** |
| **Total** | | **82 passing / 1 skipped** |

## Backlog (Prioritized after Phase 4)

### P1 — Enterprise sales readiness
- **Enterprise SSO (SAML/OIDC)** via WorkOS or Okta — needs WorkOS account.
- **Virus scanning** for uploaded documents (ClamAV sidecar or VirusTotal API). Field `virus_scan_status` already in schema.
- **Accessibility (WCAG 2.1 AA)** + i18n foundation (react-i18next).

### P2 — Vision completion
- **Geolocation supplier matching** (extend `supplier_companies.service_areas` with geo polygons / radius eligibility).
- **AI-assisted bid scoring** using Emergent LLM key (multi-attribute scoring suggestions, human-approved).
- **PO / contract e-signature** (DocuSign).
- **ERP/CRM adapter framework** (SAP / Oracle / NetSuite / Salesforce).

### P3 — Scale architecture
- **Redis Pub/Sub** for WebSocket multi-replica scaling.
- **Elasticsearch / OpenSearch** for advanced search across events, suppliers, audit logs.
- **Full router-by-router split** of `server.py` into `routers/auth.py`, `routers/events.py`, `routers/bids.py`, etc.

## Known Limitations (Phase 4)
- **MFA email**: `EMAIL_PROVIDER` defaults to `console` (logs only). Set to `resend` + provide `RESEND_API_KEY` to enable real delivery.
- **Document storage**: `STORAGE_PROVIDER` defaults to `local`. Set to `s3` + provide `S3_BUCKET` / `AWS_REGION` / AWS credentials for durability.
- **Stripe**: still using `sk_test_emergent` stub. Replace `STRIPE_API_KEY` for live billing.
- **No virus scanning yet**: documents land with `virus_scan_status=pending` — wire ClamAV/VirusTotal in Phase 5.
- **WebSocket scaling**: single-process broadcast (no Redis fanout).

## Environment Variables
| Var | Purpose | Default |
|-----|---------|---------|
| `MONGO_URL` | Mongo connection | required |
| `DB_NAME` | Mongo db | required |
| `JWT_SECRET` | JWT signing | required |
| `WEBHOOK_SECRET` | HMAC signing for outbound webhooks | required |
| `WEBHOOK_POLL_INTERVAL` | Dispatcher poll seconds | `10` |
| `EMAIL_PROVIDER` | `console` / `resend` | `console` |
| `EMAIL_FROM` | From-address (resend) | example.com |
| `RESEND_API_KEY` | Resend API key | unset |
| `EMAIL_AUDIT_LOG` | Persist to email_log | `1` |
| `STORAGE_PROVIDER` | `local` / `s3` | `local` |
| `STORAGE_LOCAL_DIR` | Local upload dir | `/app/uploads` |
| `S3_BUCKET` | S3 bucket name | unset |
| `AWS_REGION` | AWS region | `us-east-1` |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | AWS creds | unset |
| `S3_PRESIGN_TTL_SECONDS` | Signed URL TTL | `300` |

## Next Tasks
1. Provide Resend API key → `EMAIL_PROVIDER=resend` to light up real OTP delivery.
2. Provide AWS credentials + S3 bucket → `STORAGE_PROVIDER=s3` to harden uploads.
3. Decide SSO vendor (WorkOS / Okta) for Phase 5 P1.
4. Decide e-signature vendor (DocuSign) for Phase 5 P2.
