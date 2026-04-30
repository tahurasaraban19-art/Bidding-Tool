"""
Email delivery abstraction.

Providers
---------
- ``console`` (default, dev-safe) — logs messages and writes them to the
  ``email_log`` collection so flows remain testable without external creds.
- ``resend`` — POSTs to the Resend HTTP API using ``RESEND_API_KEY``.

Switching providers is done purely via environment variables. No code change
is required to graduate from dev to production.

Environment
-----------
- ``EMAIL_PROVIDER``       = "console" | "resend"   (default "console")
- ``EMAIL_FROM``           = "Bidding Platform <noreply@yourdomain.com>"
- ``RESEND_API_KEY``       = Resend secret key (required when provider=resend)
- ``EMAIL_AUDIT_LOG``      = "1" to also write a row to ``email_log`` (default on)

Every send returns ``EmailResult`` with provider, ok flag, message_id (when
available), and any error text, so callers can audit.
"""
from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger("biddingplatform.email")


@dataclass
class EmailResult:
    ok: bool
    provider: str
    message_id: Optional[str] = None
    error: Optional[str] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EmailService:
    """Provider-agnostic email sender. Single instance is shared per app."""

    def __init__(self, db) -> None:
        self.db = db
        self.provider = (os.environ.get("EMAIL_PROVIDER") or "console").lower().strip()
        self.from_addr = os.environ.get("EMAIL_FROM") or "Bidding Platform <noreply@example.com>"
        self.resend_key = os.environ.get("RESEND_API_KEY") or ""
        self.audit = os.environ.get("EMAIL_AUDIT_LOG", "1") == "1"

    # ------------------------------------------------------------------ public
    async def send(
        self,
        *,
        to: str,
        subject: str,
        html: str,
        text: Optional[str] = None,
        category: str = "general",
        meta: Optional[dict] = None,
    ) -> EmailResult:
        """Send a transactional email. Never raises — returns EmailResult."""
        try:
            if self.provider == "resend":
                result = await self._send_resend(to, subject, html, text)
            else:
                result = self._send_console(to, subject, html, text)
        except Exception as exc:  # defensive
            logger.exception("email.send unexpected failure")
            result = EmailResult(ok=False, provider=self.provider, error=str(exc))

        if self.audit:
            await self._record(to=to, subject=subject, category=category, meta=meta, result=result)
        return result

    # --------------------------------------------------------------- providers
    def _send_console(self, to: str, subject: str, html: str, text: Optional[str]) -> EmailResult:
        body_preview = (text or html)[:200].replace("\n", " ")
        logger.info(
            "[email:console] to=%s subject=%s body=%s",
            to,
            subject,
            body_preview,
        )
        return EmailResult(ok=True, provider="console", message_id=f"console-{uuid.uuid4()}")

    async def _send_resend(self, to: str, subject: str, html: str, text: Optional[str]) -> EmailResult:
        if not self.resend_key:
            return EmailResult(
                ok=False,
                provider="resend",
                error="RESEND_API_KEY not configured",
            )
        payload = {
            "from": self.from_addr,
            "to": [to],
            "subject": subject,
            "html": html,
        }
        if text:
            payload["text"] = text
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(
                "https://api.resend.com/emails",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.resend_key}",
                    "Content-Type": "application/json",
                },
            )
        if r.status_code >= 300:
            return EmailResult(ok=False, provider="resend", error=f"http {r.status_code}: {r.text[:300]}")
        data = r.json() if r.content else {}
        return EmailResult(ok=True, provider="resend", message_id=data.get("id"))

    # --------------------------------------------------------------- auditing
    async def _record(self, *, to: str, subject: str, category: str, meta: Optional[dict], result: EmailResult) -> None:
        try:
            await self.db.email_log.insert_one({
                "id": str(uuid.uuid4()),
                "to": to,
                "subject": subject,
                "category": category,
                "provider": result.provider,
                "ok": result.ok,
                "message_id": result.message_id,
                "error": result.error,
                "meta": meta or {},
                "created_at": _now_iso(),
            })
        except Exception:
            logger.exception("email_log insert failed")


# ------------------------------------------------------------------- templates
def render_otp_email(code: str, *, ttl_minutes: int = 5) -> tuple[str, str]:
    subject = f"Your verification code: {code}"
    html = f"""
    <div style="font-family: Inter, system-ui, sans-serif; padding: 24px; color: #0f172a;">
      <h2 style="margin:0 0 16px">Bidding Platform sign-in code</h2>
      <p>Your verification code is:</p>
      <p style="font-size:32px; font-weight:700; letter-spacing:6px; background:#f1f5f9; padding:16px 20px; display:inline-block; border-radius:8px;">{code}</p>
      <p style="color:#64748b; font-size:13px;">This code expires in {ttl_minutes} minutes. Do not share it with anyone.</p>
    </div>
    """
    text = f"Your verification code is {code}. It expires in {ttl_minutes} minutes."
    return subject, html, text  # type: ignore[return-value]
