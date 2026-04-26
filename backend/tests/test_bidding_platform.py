"""End-to-end backend tests for Bidding Platform V3 (Phase 1).

Covers: auth, suppliers, event lifecycle, bidding, audit, stats.
Uses seeded credentials from /app/memory/test_credentials.md.
"""
import os
import time
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://builder-hub-473.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@biddingplatform.com", "password": "Admin@123"}
BUYER = {"email": "buyer@acme.com", "password": "Buyer@123"}
SUP1 = {"email": "supplier@globex.com", "password": "Supplier@123"}
SUP2 = {"email": "supplier@initech.com", "password": "Supplier@123"}


def _login(creds):
    r = requests.post(f"{API}/auth/login", json=creds, timeout=30)
    assert r.status_code == 200, f"Login failed for {creds['email']}: {r.status_code} {r.text}"
    data = r.json()
    return data["access_token"], data["user"]


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def tokens():
    out = {}
    for k, c in [("admin", ADMIN), ("buyer", BUYER), ("sup1", SUP1), ("sup2", SUP2)]:
        tok, user = _login(c)
        out[k] = {"token": tok, "user": user}
    return out


# ---------- Health & Auth ----------
class TestHealthAndAuth:
    def test_health(self):
        r = requests.get(f"{API}/", timeout=15)
        assert r.status_code == 200
        assert r.json().get("status") == "ok"

    def test_login_admin(self):
        tok, u = _login(ADMIN)
        assert u["role"] == "platform_admin"
        assert u["email"] == ADMIN["email"]
        assert isinstance(tok, str) and len(tok) > 20

    def test_login_invalid(self):
        r = requests.post(f"{API}/auth/login", json={"email": ADMIN["email"], "password": "wrong"}, timeout=15)
        assert r.status_code == 401

    def test_me_with_bearer(self, tokens):
        r = requests.get(f"{API}/auth/me", headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["email"] == BUYER["email"]
        assert r.json()["role"] == "buyer_admin"

    def test_me_without_token(self):
        r = requests.get(f"{API}/auth/me", timeout=15)
        assert r.status_code in (401, 403)

    def test_logout(self, tokens):
        r = requests.post(f"{API}/auth/logout", headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200

    def test_register_buyer_and_supplier(self):
        uniq = uuid.uuid4().hex[:8]
        # buyer
        b = {
            "email": f"TEST_buyer_{uniq}@test.com",
            "password": "Test@1234",
            "name": "TEST Buyer",
            "role": "buyer_admin",
            "company_name": f"TEST Buyer Co {uniq}",
        }
        r = requests.post(f"{API}/auth/register", json=b, timeout=20)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["user"]["role"] == "buyer_admin"
        assert d["user"].get("tenant_id")
        assert d["access_token"]

        # supplier
        s = {
            "email": f"TEST_sup_{uniq}@test.com",
            "password": "Test@1234",
            "name": "TEST Sup",
            "role": "supplier_admin",
            "company_name": f"TEST Sup Co {uniq}",
            "categories": ["IT"], "service_areas": ["US"],
        }
        r = requests.post(f"{API}/auth/register", json=s, timeout=20)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["user"]["role"] == "supplier_admin"
        assert d["user"].get("supplier_company_id")

    def test_register_duplicate(self):
        r = requests.post(f"{API}/auth/register", json={
            "email": ADMIN["email"], "password": "X", "name": "X",
            "role": "buyer_admin", "company_name": "X",
        }, timeout=15)
        assert r.status_code in (400, 422)


# ---------- Suppliers ----------
class TestSuppliers:
    def test_list_suppliers(self, tokens):
        r = requests.get(f"{API}/suppliers", headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)
        assert len(r.json()) >= 2

    def test_supplier_me(self, tokens):
        r = requests.get(f"{API}/suppliers/me", headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200
        assert "name" in r.json()

    def test_buyer_cannot_get_supplier_me(self, tokens):
        r = requests.get(f"{API}/suppliers/me", headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code in (403, 401)

    def test_update_supplier_profile(self, tokens):
        body = {"description": f"updated {uuid.uuid4().hex[:6]}"}
        r = requests.patch(f"{API}/suppliers/me", json=body, headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json().get("description") == body["description"]

    def test_set_supplier_status_admin(self, tokens):
        # find a supplier id
        r = requests.get(f"{API}/suppliers", headers=_h(tokens["admin"]["token"]), timeout=15)
        assert r.status_code == 200
        sup_id = r.json()[0]["id"]
        r = requests.post(f"{API}/suppliers/{sup_id}/status",
                          json={"status": "approved", "reason": "test"},
                          headers=_h(tokens["admin"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["status"] == "approved"

    def test_supplier_cannot_set_status(self, tokens):
        r = requests.get(f"{API}/suppliers", headers=_h(tokens["sup1"]["token"]), timeout=15)
        sup_id = r.json()[0]["id"]
        r = requests.post(f"{API}/suppliers/{sup_id}/status",
                          json={"status": "rejected"},
                          headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 403


# ---------- Event lifecycle + Bidding (full e2e) ----------
class TestEventLifecycleAndBidding:
    """Full happy path: create -> submit -> approve(admin) -> launch -> bids -> close -> award."""

    @pytest.fixture(scope="class")
    def supplier_ids(self, tokens):
        r = requests.get(f"{API}/suppliers", headers=_h(tokens["admin"]["token"]), timeout=15)
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        sup2_id = tokens["sup2"]["user"]["supplier_company_id"]
        return {"sup1": sup1_id, "sup2": sup2_id}

    @pytest.fixture(scope="class")
    def event(self, tokens, supplier_ids):
        body = {
            "title": f"TEST Event {uuid.uuid4().hex[:6]}",
            "description": "test reverse auction",
            "auction_type": "reverse",
            "currency": "USD",
            "bid_increment_type": "fixed",
            "bid_increment_value": 10,
            "tie_breaker": "earliest",
            "duration_minutes": 30,
            "lots": [
                {"name": "Lot A", "quantity": 100, "uom": "ea", "starting_price": 1000, "reserve_price": 500},
                {"name": "Lot B", "quantity": 50, "uom": "ea", "starting_price": 500, "reserve_price": 200},
            ],
            "invited_supplier_company_ids": [supplier_ids["sup1"], supplier_ids["sup2"]],
        }
        r = requests.post(f"{API}/events", json=body, headers=_h(tokens["buyer"]["token"]), timeout=20)
        assert r.status_code == 200, r.text
        ev = r.json()
        assert ev["status"] == "draft"
        assert len(ev["lots"]) == 2
        return ev

    def test_supplier_blocked_from_draft(self, tokens, event):
        r = requests.get(f"{API}/events/{event['id']}", headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 403

    def test_buyer_list_events(self, tokens, event):
        r = requests.get(f"{API}/events", headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert any(e["id"] == event["id"] for e in r.json())

    def test_supplier_list_excludes_draft(self, tokens, event):
        r = requests.get(f"{API}/events", headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200
        assert not any(e["id"] == event["id"] for e in r.json())

    def test_patch_draft_event(self, tokens, event):
        r = requests.patch(f"{API}/events/{event['id']}",
                           json={"description": "updated desc"},
                           headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["description"] == "updated desc"

    def test_submit_event(self, tokens, event):
        r = requests.post(f"{API}/events/{event['id']}/submit",
                          headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["status"] == "submitted"

    def test_sod_block_self_approve(self, tokens, event):
        # buyer who created cannot approve
        r = requests.post(f"{API}/events/{event['id']}/approve",
                          headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 403

    def test_admin_approve(self, tokens, event):
        r = requests.post(f"{API}/events/{event['id']}/approve",
                          headers=_h(tokens["admin"]["token"]), timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "approved"

    def test_buyer_launch(self, tokens, event):
        r = requests.post(f"{API}/events/{event['id']}/launch",
                          headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["status"] == "live"

    def test_supplier_now_sees_event(self, tokens, event):
        r = requests.get(f"{API}/events/{event['id']}", headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["status"] == "live"

    def test_uninvited_supplier_blocked(self, tokens, event, supplier_ids):
        # sup2 IS invited; create new supplier and ensure not invited
        uniq = uuid.uuid4().hex[:8]
        r = requests.post(f"{API}/auth/register", json={
            "email": f"TEST_u_{uniq}@test.com", "password": "Test@1234",
            "name": "U", "role": "supplier_admin", "company_name": f"TEST U {uniq}",
        }, timeout=20)
        tok = r.json()["access_token"]
        r = requests.get(f"{API}/events/{event['id']}", headers=_h(tok), timeout=15)
        assert r.status_code == 403

    def test_place_bids_and_decrement(self, tokens, event):
        ev = requests.get(f"{API}/events/{event['id']}", headers=_h(tokens["buyer"]["token"])).json()
        lot_a = ev["lots"][0]; lot_b = ev["lots"][1]

        # sup1 bid on Lot A 990 (start 1000, fixed inc 10 -> max 990)
        r = requests.post(f"{API}/events/{event['id']}/bids",
                          json={"lot_id": lot_a["id"], "amount": 990, "lead_time_days": 5},
                          headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200, r.text

        # sup1 invalid bid above max
        r = requests.post(f"{API}/events/{event['id']}/bids",
                          json={"lot_id": lot_a["id"], "amount": 985, "lead_time_days": 5},
                          headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 400  # 985 > 990-10=980

        # sup2 bid 980 on Lot A (winning)
        r = requests.post(f"{API}/events/{event['id']}/bids",
                          json={"lot_id": lot_a["id"], "amount": 980, "lead_time_days": 7},
                          headers=_h(tokens["sup2"]["token"]), timeout=15)
        assert r.status_code == 200

        # sup1 wins Lot B at 490
        r = requests.post(f"{API}/events/{event['id']}/bids",
                          json={"lot_id": lot_b["id"], "amount": 490, "lead_time_days": 5},
                          headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200

    def test_leaderboard_masked_during_live(self, tokens, event):
        r = requests.get(f"{API}/events/{event['id']}/bids",
                         headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        data = r.json()
        # buyer during live should see masked S-XXXXXX labels
        for lot in data["lots"]:
            for entry in lot["leaderboard"]:
                assert entry.get("supplier_label", "").startswith("S-"), entry

    def test_supplier_sees_self_as_you(self, tokens, event):
        r = requests.get(f"{API}/events/{event['id']}/bids",
                         headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200
        found_you = False
        for lot in r.json()["lots"]:
            for e in lot["leaderboard"]:
                if e.get("mine"):
                    assert e["supplier_label"] == "You"
                    found_you = True
        assert found_you

    def test_close_event(self, tokens, event):
        r = requests.post(f"{API}/events/{event['id']}/close",
                          headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["status"] == "closed"

    def test_leaderboard_revealed_after_close(self, tokens, event):
        r = requests.get(f"{API}/events/{event['id']}/bids",
                         headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        # buyer after close should see real supplier names (not S-XXX prefix necessarily)
        revealed = False
        for lot in r.json()["lots"]:
            for e in lot["leaderboard"]:
                if "supplier_company_id" in e:
                    revealed = True
        assert revealed, "buyer should see supplier_company_id after close"

    def test_admin_award(self, tokens, event):
        r = requests.post(f"{API}/events/{event['id']}/award",
                          headers=_h(tokens["admin"]["token"]), timeout=20)
        assert r.status_code == 200, r.text
        ev = r.json()
        assert ev["status"] == "awarded"
        assert ev["award"] is not None
        # Lot A winner should be sup2 at 980; Lot B sup1 at 490
        sup1_id = tokens["sup1"]["user"]["supplier_company_id"]
        sup2_id = tokens["sup2"]["user"]["supplier_company_id"]
        wins = {l["lot_name"]: l for l in ev["award"]["lots"]}
        assert wins["Lot A"]["winner_supplier_company_id"] == sup2_id
        assert wins["Lot A"]["winning_amount"] == 980
        assert wins["Lot B"]["winner_supplier_company_id"] == sup1_id
        assert wins["Lot B"]["winning_amount"] == 490

    def test_bid_on_non_live_fails(self, tokens, event):
        ev = requests.get(f"{API}/events/{event['id']}", headers=_h(tokens["buyer"]["token"])).json()
        r = requests.post(f"{API}/events/{event['id']}/bids",
                          json={"lot_id": ev["lots"][0]["id"], "amount": 100},
                          headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 400


# ---------- Audit + Stats ----------
class TestAuditAndStats:
    def test_audit_buyer(self, tokens):
        r = requests.get(f"{API}/audit-logs", headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_audit_supplier_blocked(self, tokens):
        r = requests.get(f"{API}/audit-logs", headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 403

    def test_stats_buyer(self, tokens):
        r = requests.get(f"{API}/stats", headers=_h(tokens["buyer"]["token"]), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["scope"] == "buyer"
        assert "total_events" in d

    def test_stats_supplier(self, tokens):
        r = requests.get(f"{API}/stats", headers=_h(tokens["sup1"]["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["scope"] == "supplier"
