"""Cookie-only auth tests for refactored login (Bearer fallback removed on FE).

Verifies httpOnly cookie set on login carries through to /auth/me without
sending Authorization header.
"""
import os
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://builder-hub-473.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

BUYER = {"email": "buyer@acme.com", "password": "Buyer@123"}


class TestCookieAuth:
    def test_login_sets_cookie(self):
        s = requests.Session()
        r = s.post(f"{API}/auth/login", json=BUYER, timeout=15)
        assert r.status_code == 200
        # Cookie name from server.py
        cookie_names = {c.name for c in s.cookies}
        assert "access_token" in cookie_names, f"Expected access_token cookie; got {cookie_names}"
        # httpOnly + samesite from response headers
        set_cookie = r.headers.get("set-cookie", "")
        assert "HttpOnly" in set_cookie or "httponly" in set_cookie.lower()

    def test_me_via_cookie_only(self):
        """/auth/me should authenticate using only the cookie (no Authorization header)."""
        s = requests.Session()
        login = s.post(f"{API}/auth/login", json=BUYER, timeout=15)
        assert login.status_code == 200
        # IMPORTANT: do NOT send Authorization header
        r = s.get(f"{API}/auth/me", timeout=15)
        assert r.status_code == 200, f"Cookie auth failed: {r.status_code} {r.text}"
        assert r.json()["email"] == BUYER["email"]

    def test_logout_clears_cookie(self):
        s = requests.Session()
        s.post(f"{API}/auth/login", json=BUYER, timeout=15)
        r = s.post(f"{API}/auth/logout", timeout=15)
        assert r.status_code == 200
        # After logout, /auth/me must 401/403
        r = s.get(f"{API}/auth/me", timeout=15)
        assert r.status_code in (401, 403)

    def test_me_without_cookie_or_token(self):
        r = requests.get(f"{API}/auth/me", timeout=15)
        assert r.status_code in (401, 403)
