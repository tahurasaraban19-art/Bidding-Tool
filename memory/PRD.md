# Bidding Platform V3 — PRD

## Original Problem Statement
Build the Bidding Platform V3 from the provided developer kit. User asked the project be split into 3 phases using the default tech stack, starting with Phase 1.

## Tech Stack
- Backend: FastAPI (Python 3.11) + Motor (MongoDB) + PyJWT + bcrypt
- Frontend: React 19 + React Router + Tailwind + lucide-react + Axios
- DB: MongoDB (collections: users, tenants, supplier_companies, events, bids, audit_logs)
- Auth: JWT in httpOnly cookie + Bearer-token fallback (localStorage)

## Personas / Roles
- `platform_admin` — full access, can bypass SoD on approval
- `buyer_admin` / `buyer_creator` / `buyer_reviewer` / `buyer_approver` / `buyer_observer`
- `supplier_admin` / `supplier_bidder`

## Core Requirements (static)
- Multi-tenant with `tenant_id` isolation (buyer side)
- Reverse auction with masked supplier identities during live, revealed after close
- Event state machine: draft → submitted → approved → live → closed → awarded
- Segregation of duties (cannot approve own event unless platform_admin)
- Bid increment rules (fixed / percentage / none) + tie-breaker
- Auto-award by lowest qualifying bid per lot
- Immutable audit log of all material actions

## 3-Phase Roadmap

### Phase 1 — Core MVP (✅ DONE — 2026-01)
- JWT auth (register, login, /me, logout) with role + tenant claims
- Seeded users: platform admin, buyer (Acme Corp), suppliers (Globex, Initech)
- Multi-tenant + supplier company model
- Supplier registration, qualification approve/reject
- Event creation 5-step wizard (basics → lots → rules → suppliers → review)
- Lifecycle transitions submit/approve/launch/close/award + SoD enforcement
- Live reverse-auction bidding with min-decrement validation
- Polling-based real-time leaderboard (2.5s interval) with masked S-XXXXXX labels
- Auto-award by lowest bid per lot
- Audit log + buyer/supplier-scoped stats
- Buyer & Supplier dashboards, Events list, Event detail, Suppliers list, Supplier profile, Audit explorer

### Phase 2 — Governance, Forward Auctions & Realtime
- Forward auctions (sales) + Open events (no invite required)
- Override governance: Award Committee proposes alt winner with reason → independent Approver validates
- Dynamic extension rules (anti-snipe)
- Sealed-bid + multi-attribute auctions
- True WebSocket realtime updates
- Email notifications (SendGrid/Resend)
- Document upload (supplier certifications)
- Audit Explorer with filters & CSV/PDF export
- PO / Award Order generation
- Configurable approval hierarchies

### Phase 3 — Enterprise, Compliance & Integrations
- MFA (email OTP) + SSO/SAML/OIDC
- Anti-gaming: IP monitoring, velocity checks, proxy scoring, collusion analytics
- Advanced analytics (savings, override rate, supplier performance, scorecards)
- ERP/CRM integration adapters & webhooks
- Geolocation matching for serviceability
- Payment gateway integration
- Break-glass identity reveal procedure
- Virus scanning for attachments
- Tamper-evident audit logs (chained hashes / WORM)
- Advanced search (Elasticsearch), localization, accessibility (WCAG 2.1 AA)

## What's Implemented (Phase 1 — 2026-01-26)
- Backend: 39 e2e tests passing (35 lifecycle + auth + suppliers + audit + stats, plus 4 cookie-only auth regression tests after refactor)
- Frontend: Login (with quick-test buttons), Register (buyer/supplier), Dashboard, Events list, Event Wizard, Event Detail (live bidding + lifecycle actions + countdown), Suppliers (approve/reject), Supplier Profile, Audit Log

## Code Quality (Refactor — 2026-01-26)
- Auth uses **httpOnly+Secure+SameSite=None cookies only** (localStorage Bearer fallback removed)
- `AuthContext` value memoized via `useMemo`; `login`/`register`/`logout` wrapped in `useCallback`
- `EventDetail` decomposed into `Countdown`, `LotPanel`, `BidForm`, `Leaderboard` sub-components + `useEventData` custom hook + `eventActions.js` lookup
- `EventNew` uses stable lot keys (UUID `_key`) and `StepNumber` sub-component (no more nested ternaries)
- Magic numbers extracted to named constants (`REFRESH_INTERVAL_MS`, `BID_PULSE_MS`, `COUNTDOWN_TICK_MS`)
- All silent `catch {}` blocks now log errors with contextual prefixes
- Backend helpers extracted: `_calc_min_decrement`, `_current_best_amount`, `_validate_bid_amount`, `_build_lot_leaderboard`, `_bid_entry_for_buyer`, `_bid_entry_for_supplier`, `_seed_admin`, `_seed_buyer`, `_seed_supplier`
- `current_best` snapshot now recomputed authoritatively per-bid (no blind overwrite)
- ruff + ESLint clean

## Backlog (Prioritized)
- P0 (Phase 2): Override governance + reason capture, anti-snipe extension, WebSocket realtime, Email notifications, Forward auctions
- P1 (Phase 2): Sealed-bid mode, multi-attribute scoring, document uploads, CSV/PDF export, PO generation
- P2 (Phase 3): MFA, SSO, anti-gaming, ERP/CRM, advanced analytics, payment gateway, tamper-evident logs

## Known Limitations (Phase 1)
- Live updates use 2.5s polling (Phase 2 = WebSockets)
- Single-tenant boundary on the buyer side per registration (each buyer_admin creates their own tenant)
- `GET /api/suppliers` is visible to suppliers too (acceptable in MVP, will be scoped in Phase 2)
- No email delivery yet (notifications in Phase 2)

## Next Tasks
- Begin Phase 2 when user signals: override governance, forward auctions, WebSockets, email
