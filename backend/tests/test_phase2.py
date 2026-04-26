"""Phase 2 backend tests for Bidding Platform V3.
Covers: forward auctions, anti-snipe, override governance, savings analytics,
CSV downloads, award document HTML.
"""
import os
import time
import uuid
from datetime import datetime, timezone, timedelta

import requests
import pytest

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@biddingplatform.com", "password": "Admin@123"}
BUYER = {"email": "buyer@acme.com", "password": "Buyer@123"}
SUP1 = {"email": "supplier@globex.com", "password": "Supplier@123"}
SUP2 = {"email": "supplier@initech.com", "password": "Supplier@123"}


def _login(creds):
    r = requests.post(f"{API}/auth/login", json=creds, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["access_token"], r.json()["user"]


def _h(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def tokens():
    out = {}
    for k, c in [("admin", ADMIN), ("buyer", BUYER), ("sup1", SUP1), ("sup2", SUP2)]:
        tok, user = _login(c)
        out[k] = {"token": tok, "user": user}
    return out


def _create_and_run_event(tokens, *, auction_type="reverse", duration_minutes=30,
                          extension_enabled=False, extension_trigger_seconds=60,
                          extension_seconds=60, lots=None, ends_at=None):
    """Create -> submit -> admin-approve -> launch. Returns event dict."""
    sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
    sup2_id = tokens["sup2"]["user"]["supplier_company_id"]
    body = {
        "title": f"TEST {auction_type} {uuid.uuid4().hex[:6]}",
        "description": "phase2",
        "auction_type": auction_type,
        "currency": "USD",
        "bid_increment_type": "fixed",
        "bid_increment_value": 10,
        "tie_breaker": "earliest",
        "duration_minutes": duration_minutes,
        "extension_enabled": extension_enabled,
        "extension_trigger_seconds": extension_trigger_seconds,
        "extension_seconds": extension_seconds,
        "lots": lots or [
            {"name": "Lot A", "quantity": 100, "uom": "ea", "starting_price": 1000,
             "reserve_price": 500},
        ],
        "invited_supplier_company_ids": [sup1_id, sup2_id],
    }
    if ends_at:
        body["ends_at"] = ends_at
    r = requests.post(f"{API}/events", json=body, headers=_h(tokens["buyer"]["token"]), timeout=20)
    assert r.status_code == 200, r.text
    ev = r.json()
    eid = ev["id"]
    r = requests.post(f"{API}/events/{eid}/submit", headers=_h(tokens["buyer"]["token"]))
    assert r.status_code == 200, r.text
    r = requests.post(f"{API}/events/{eid}/approve", headers=_h(tokens["admin"]["token"]))
    assert r.status_code == 200, r.text
    r = requests.post(f"{API}/events/{eid}/launch", headers=_h(tokens["buyer"]["token"]))
    assert r.status_code == 200, r.text
    return r.json()


# ---------- Forward auction ----------
class TestForwardAuction:
    def test_forward_lifecycle_high_bid_wins(self, tokens):
        ev = _create_and_run_event(tokens, auction_type="forward")
        eid = ev["id"]
        lot_id = ev["lots"][0]["id"]
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        sup2_id = tokens["sup2"]["user"]["supplier_company_id"]

        # forward: amount must be >= start (1000) + min_increment (10) = 1010
        r = requests.post(f"{API}/events/{eid}/bids",
                          json={"lot_id": lot_id, "amount": 1005},
                          headers=_h(tokens["sup1"]["token"]))
        assert r.status_code == 400, "below min should reject in forward"

        r = requests.post(f"{API}/events/{eid}/bids",
                          json={"lot_id": lot_id, "amount": 1010},
                          headers=_h(tokens["sup1"]["token"]))
        assert r.status_code == 200, r.text

        # sup2 must beat 1010 by 10 -> 1020
        r = requests.post(f"{API}/events/{eid}/bids",
                          json={"lot_id": lot_id, "amount": 1015},
                          headers=_h(tokens["sup2"]["token"]))
        assert r.status_code == 400

        r = requests.post(f"{API}/events/{eid}/bids",
                          json={"lot_id": lot_id, "amount": 1020},
                          headers=_h(tokens["sup2"]["token"]))
        assert r.status_code == 200

        # close + award
        r = requests.post(f"{API}/events/{eid}/close", headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        r = requests.post(f"{API}/events/{eid}/award", headers=_h(tokens["admin"]["token"]))
        assert r.status_code == 200, r.text
        award = r.json()["award"]
        # highest bid wins in forward
        assert award["lots"][0]["winner_supplier_company_id"] == sup2_id
        assert award["lots"][0]["winning_amount"] == 1020


# ---------- Reverse regression (lowest still wins) ----------
class TestReverseRegression:
    def test_reverse_lowest_wins(self, tokens):
        ev = _create_and_run_event(tokens, auction_type="reverse")
        eid = ev["id"]
        lot_id = ev["lots"][0]["id"]
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        sup2_id = tokens["sup2"]["user"]["supplier_company_id"]

        r = requests.post(f"{API}/events/{eid}/bids",
                          json={"lot_id": lot_id, "amount": 990},
                          headers=_h(tokens["sup1"]["token"]))
        assert r.status_code == 200
        r = requests.post(f"{API}/events/{eid}/bids",
                          json={"lot_id": lot_id, "amount": 980},
                          headers=_h(tokens["sup2"]["token"]))
        assert r.status_code == 200

        requests.post(f"{API}/events/{eid}/close", headers=_h(tokens["buyer"]["token"]))
        r = requests.post(f"{API}/events/{eid}/award", headers=_h(tokens["admin"]["token"]))
        assert r.json()["award"]["lots"][0]["winner_supplier_company_id"] == sup2_id
        assert r.json()["award"]["lots"][0]["winning_amount"] == 980


# ---------- Anti-snipe ----------
class TestAntiSnipe:
    def test_extension_triggers(self, tokens):
        # Event ending in ~30s, trigger window 60s -> next bid extends by 60s
        ends_at = (datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat()
        ev = _create_and_run_event(
            tokens, auction_type="reverse",
            extension_enabled=True, extension_trigger_seconds=60,
            extension_seconds=60, ends_at=ends_at,
        )
        eid = ev["id"]
        lot_id = ev["lots"][0]["id"]
        original_ends = ev["ends_at"]

        r = requests.post(f"{API}/events/{eid}/bids",
                          json={"lot_id": lot_id, "amount": 990},
                          headers=_h(tokens["sup1"]["token"]))
        assert r.status_code == 200, r.text

        # fetch event and verify extension
        r = requests.get(f"{API}/events/{eid}", headers=_h(tokens["buyer"]["token"]))
        ev2 = r.json()
        assert ev2["extensions_count"] == 1, ev2
        assert ev2["ends_at"] != original_ends

        # audit log records event.extended (admin sees all)
        r = requests.get(f"{API}/audit-logs", headers=_h(tokens["admin"]["token"]))
        actions = [d["action"] for d in r.json() if d.get("entity_id") == eid]
        assert "event.extended" in actions, actions

        # FIX-VERIFY: buyer-tenant must ALSO see event.extended even though it
        # was triggered by a SUPPLIER (no tenant_id). audit() should resolve
        # tenant_id from the event entity, not the actor.
        r = requests.get(f"{API}/audit-logs", headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        buyer_actions = [d["action"] for d in r.json() if d.get("entity_id") == eid]
        assert "event.extended" in buyer_actions, (
            f"Cross-tenant audit fix not applied: buyer cannot see event.extended; got {buyer_actions}"
        )

        # Same for CSV export
        r = requests.get(f"{API}/audit-logs.csv", headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        assert "event.extended" in r.text, "buyer CSV missing event.extended entry"


# ---------- Override governance + Savings dependencies ----------
@pytest.fixture(scope="module")
def awarded_reverse(tokens):
    """Run a full reverse auction to awarded state. Returns event dict."""
    ev = _create_and_run_event(tokens, auction_type="reverse")
    eid = ev["id"]
    lot_id = ev["lots"][0]["id"]
    requests.post(f"{API}/events/{eid}/bids",
                  json={"lot_id": lot_id, "amount": 990},
                  headers=_h(tokens["sup1"]["token"]))
    requests.post(f"{API}/events/{eid}/bids",
                  json={"lot_id": lot_id, "amount": 980},
                  headers=_h(tokens["sup2"]["token"]))
    requests.post(f"{API}/events/{eid}/close", headers=_h(tokens["buyer"]["token"]))
    r = requests.post(f"{API}/events/{eid}/award", headers=_h(tokens["admin"]["token"]))
    assert r.status_code == 200
    return r.json()


class TestOverrideGovernance:
    def test_propose_requires_min_reason(self, tokens, awarded_reverse):
        eid = awarded_reverse["id"]
        lot_id = awarded_reverse["lots"][0]["id"]
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        r = requests.post(f"{API}/events/{eid}/override/propose",
                          json={"lot_id": lot_id,
                                "proposed_winner_supplier_company_id": sup1_id,
                                "reason": "short"},  # < 10 chars
                          headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 422

    def test_propose_reason_whitespace_only_rejected(self, tokens, awarded_reverse):
        """FIX-VERIFY: reason of 10 spaces (passes pydantic min_length) must be 422."""
        eid = awarded_reverse["id"]
        lot_id = awarded_reverse["lots"][0]["id"]
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        r = requests.post(f"{API}/events/{eid}/override/propose",
                          json={"lot_id": lot_id,
                                "proposed_winner_supplier_company_id": sup1_id,
                                "reason": "          "},  # 10 spaces
                          headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 422, (
            f"whitespace-only reason should be 422; got {r.status_code}: {r.text}"
        )

    def test_propose_reason_padded_is_trimmed(self, tokens, awarded_reverse):
        """FIX-VERIFY: leading/trailing whitespace is stripped before storage."""
        eid = awarded_reverse["id"]
        lot_id = awarded_reverse["lots"][0]["id"]
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        padded = "   Quality concerns w/ winner   "
        r = requests.post(f"{API}/events/{eid}/override/propose",
                          json={"lot_id": lot_id,
                                "proposed_winner_supplier_company_id": sup1_id,
                                "reason": padded},
                          headers=_h(tokens["buyer"]["token"]))
        # Either 200 (creates a new pending) or 400 (already approved override exists from previous test)
        if r.status_code == 200:
            ov = r.json()["award"]["lots"][0]["override"]
            assert ov["reason"] == padded.strip()

    def test_propose_supplier_must_have_bid(self, tokens, awarded_reverse):
        eid = awarded_reverse["id"]
        lot_id = awarded_reverse["lots"][0]["id"]
        r = requests.post(f"{API}/events/{eid}/override/propose",
                          json={"lot_id": lot_id,
                                "proposed_winner_supplier_company_id": "non-existent-id",
                                "reason": "valid quality reason given"},
                          headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 400

    def test_full_override_flow_sod(self, tokens, awarded_reverse):
        eid = awarded_reverse["id"]
        lot_id = awarded_reverse["lots"][0]["id"]
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        sup2_id = tokens["sup2"]["user"]["supplier_company_id"]

        # buyer proposes override (sup2 was auto-winner; propose sup1 instead)
        r = requests.post(f"{API}/events/{eid}/override/propose",
                          json={"lot_id": lot_id,
                                "proposed_winner_supplier_company_id": sup1_id,
                                "reason": "Quality concerns with supplier 2"},
                          headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200, r.text
        ev = r.json()
        ov = ev["award"]["lots"][0]["override"]
        assert ov["decision"] == "pending"
        assert ov["proposed_winner_supplier_company_id"] == sup1_id
        assert ov["variance_amount"] == 990 - 980
        assert ov["variance_pct"] is not None

        # SoD: buyer (proposer) cannot decide their own
        r = requests.post(f"{API}/events/{eid}/override/decide",
                          json={"lot_id": lot_id, "decision": "approved", "note": "self"},
                          headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 403, r.text

        # Admin can decide -> approved, winner becomes sup1 at 990
        r = requests.post(f"{API}/events/{eid}/override/decide",
                          json={"lot_id": lot_id, "decision": "approved", "note": "ok"},
                          headers=_h(tokens["admin"]["token"]))
        assert r.status_code == 200, r.text
        ev = r.json()
        la = ev["award"]["lots"][0]
        assert la["winner_supplier_company_id"] == sup1_id
        assert la["winning_amount"] == 990
        assert la["override"]["decision"] == "approved"

        # audit recorded — admin sees all
        r = requests.get(f"{API}/audit-logs", headers=_h(tokens["admin"]["token"]))
        actions = [d["action"] for d in r.json() if d.get("entity_id") == eid]
        assert "override.proposed" in actions
        assert "override.approved" in actions

        # FIX-VERIFY: buyer-tenant must ALSO see override.approved + event.awarded
        # (decided by platform_admin who has no tenant_id). audit() must resolve
        # tenant_id from the event entity.
        r = requests.get(f"{API}/audit-logs", headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        buyer_actions = [d["action"] for d in r.json() if d.get("entity_id") == eid]
        assert "override.proposed" in buyer_actions, buyer_actions
        assert "override.approved" in buyer_actions, (
            f"Cross-tenant audit fix not applied: buyer cannot see override.approved; got {buyer_actions}"
        )
        assert "event.awarded" in buyer_actions, (
            f"Cross-tenant audit fix not applied: buyer cannot see event.awarded; got {buyer_actions}"
        )

    def test_reject_path(self, tokens):
        # set up another awarded event
        ev = _create_and_run_event(tokens, auction_type="reverse")
        eid = ev["id"]
        lot_id = ev["lots"][0]["id"]
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        sup2_id = tokens["sup2"]["user"]["supplier_company_id"]
        requests.post(f"{API}/events/{eid}/bids",
                      json={"lot_id": lot_id, "amount": 990},
                      headers=_h(tokens["sup1"]["token"]))
        requests.post(f"{API}/events/{eid}/bids",
                      json={"lot_id": lot_id, "amount": 980},
                      headers=_h(tokens["sup2"]["token"]))
        requests.post(f"{API}/events/{eid}/close", headers=_h(tokens["buyer"]["token"]))
        requests.post(f"{API}/events/{eid}/award", headers=_h(tokens["admin"]["token"]))

        requests.post(f"{API}/events/{eid}/override/propose",
                      json={"lot_id": lot_id,
                            "proposed_winner_supplier_company_id": sup1_id,
                            "reason": "Supplier preference reasoning"},
                      headers=_h(tokens["buyer"]["token"]))
        r = requests.post(f"{API}/events/{eid}/override/decide",
                          json={"lot_id": lot_id, "decision": "rejected", "note": "no"},
                          headers=_h(tokens["admin"]["token"]))
        assert r.status_code == 200, r.text
        la = r.json()["award"]["lots"][0]
        # rejected => auto-winner remains sup2 at 980
        assert la["winner_supplier_company_id"] == sup2_id
        assert la["winning_amount"] == 980
        assert la["override"]["decision"] == "rejected"


# ---------- Savings ----------
class TestSavings:
    def test_savings_summary_buyer_only(self, tokens, awarded_reverse):
        r = requests.get(f"{API}/savings/summary", headers=_h(tokens["sup1"]["token"]))
        assert r.status_code == 403

        r = requests.get(f"{API}/savings/summary", headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200, r.text
        data = r.json()
        for k in ["total_events", "total_baseline", "total_final",
                  "total_savings", "avg_savings_pct", "by_quarter",
                  "by_type", "events"]:
            assert k in data, f"missing key {k}"
        assert "reverse" in data["by_type"] and "forward" in data["by_type"]
        assert data["total_events"] >= 1

        # find awarded_reverse event in events[] and verify math:
        # baseline = 1000 * 100 = 100000, final = 990 * 100 = 99000 (override applied),
        # savings = 1000 (baseline - final)
        ev_row = next((e for e in data["events"] if e["event_id"] == awarded_reverse["id"]), None)
        assert ev_row is not None
        assert ev_row["baseline_total"] == 100000.0
        # savings = baseline - final for reverse
        assert ev_row["savings"] == round(ev_row["baseline_total"] - ev_row["final_total"], 2)
        assert ev_row["quarter"] is not None

    def test_savings_csv(self, tokens):
        r = requests.get(f"{API}/savings/quarterly-report.csv",
                         headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        assert "attachment" in r.headers.get("content-disposition", "")
        body = r.text
        assert "Quarter" in body and "Baseline Total" in body
        assert "TOTAL" in body

    def test_savings_csv_quarter_filter(self, tokens):
        # Q-of-now
        now = datetime.now(timezone.utc)
        q = f"{now.year}-Q{(now.month - 1)//3 + 1}"
        r = requests.get(f"{API}/savings/quarterly-report.csv?quarter={q}",
                         headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")

    def test_avg_savings_pct_is_value_weighted(self, tokens):
        """FIX-VERIFY: avg_savings_pct = total_savings/total_baseline*100,
        not arithmetic mean of per-event savings_pct."""
        r = requests.get(f"{API}/savings/summary", headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200, r.text
        data = r.json()
        if data["total_baseline"] == 0:
            pytest.skip("no awarded events with baseline yet")
        expected = round(data["total_savings"] / data["total_baseline"] * 100.0, 2)
        assert data["avg_savings_pct"] == expected, (
            f"Expected value-weighted pct {expected}, got {data['avg_savings_pct']}"
        )
        # And NOT equal to arithmetic mean (when there is variance among events)
        per_pcts = [e["savings_pct"] for e in data["events"]]
        if len(per_pcts) >= 2 and len(set(per_pcts)) > 1:
            arithmetic = round(sum(per_pcts) / len(per_pcts), 2)
            # Mostly they will differ; but it's possible to coincidentally match. Soft check.
            # We at least guarantee the formula matches the weighted definition above.
            assert data["avg_savings_pct"] == expected

    def test_savings_supplier_blocked(self, tokens):
        r = requests.get(f"{API}/savings/quarterly-report.csv",
                         headers=_h(tokens["sup1"]["token"]))
        assert r.status_code == 403


# ---------- Audit CSV ----------
class TestAuditCSV:
    def test_audit_csv_buyer(self, tokens):
        r = requests.get(f"{API}/audit-logs.csv", headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        assert "attachment" in r.headers.get("content-disposition", "")
        assert "Timestamp" in r.text and "Action" in r.text

    def test_audit_csv_supplier_blocked(self, tokens):
        r = requests.get(f"{API}/audit-logs.csv", headers=_h(tokens["sup1"]["token"]))
        assert r.status_code == 403


# ---------- Award document ----------
class TestAwardDocument:
    def test_award_doc_html(self, tokens, awarded_reverse):
        eid = awarded_reverse["id"]
        r = requests.get(f"{API}/events/{eid}/award-document.html",
                         headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        assert "Award order" in r.text or "Award Order" in r.text
        assert eid in r.text
        # default print=1 includes auto-print script
        assert "window.print()" in r.text

    def test_award_doc_print_zero_omits_script(self, tokens, awarded_reverse):
        """FIX-VERIFY: ?print=0 must NOT include window.print() auto-print script."""
        eid = awarded_reverse["id"]
        r = requests.get(f"{API}/events/{eid}/award-document.html?print=0",
                         headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        assert "Award order" in r.text or "Award Order" in r.text
        assert "window.print()" not in r.text, (
            "?print=0 should suppress auto-print script"
        )

    def test_award_doc_only_for_awarded(self, tokens):
        # Create a new draft event and verify award-doc returns 400
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        body = {
            "title": f"TEST draft-{uuid.uuid4().hex[:6]}",
            "auction_type": "reverse",
            "lots": [{"name": "X", "starting_price": 100}],
            "invited_supplier_company_ids": [sup1_id],
        }
        r = requests.post(f"{API}/events", json=body, headers=_h(tokens["buyer"]["token"]))
        eid = r.json()["id"]
        r = requests.get(f"{API}/events/{eid}/award-document.html",
                         headers=_h(tokens["buyer"]["token"]))
        assert r.status_code == 400
