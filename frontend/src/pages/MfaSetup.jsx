import React, { useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { useAuth } from "@/contexts/AuthContext";
import { ShieldCheck, KeyRound } from "lucide-react";

export default function MfaSetup() {
  const { user, refetch } = useAuth();
  const [phase, setPhase] = useState("idle"); // idle | sent | verified
  const [code, setCode] = useState("");
  const [devCode, setDevCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const send = async () => {
    setBusy(true); setErr("");
    try {
      const { data } = await api.post("/auth/mfa/setup", { email: user.email });
      setDevCode(data.dev_code || "");
      setPhase("sent");
    } catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
    finally { setBusy(false); }
  };

  const verify = async () => {
    setBusy(true); setErr("");
    try {
      await api.post("/auth/mfa/verify", { email: user.email, code });
      setPhase("verified"); refetch();
    } catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
    finally { setBusy(false); }
  };

  return (
    <div className="p-8 max-w-2xl" data-testid="mfa-setup-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Security</div>
      <h1 className="font-display text-3xl font-bold tracking-tight mb-2">Multi-factor authentication</h1>
      <p className="text-sm text-slate-600 mb-6">Add a second factor to your account using an Email OTP code.</p>

      <div className="border border-slate-200 p-6">
        {user.mfa_enabled && phase !== "sent" && (
          <div className="text-sm text-green-800 bg-green-50 border border-green-200 px-3 py-2 mb-4 flex items-center gap-2">
            <ShieldCheck size={14}/> MFA is currently <strong>enabled</strong> for {user.email}.
          </div>
        )}
        {phase === "idle" && (
          <button data-testid="mfa-send" onClick={send} disabled={busy}
            className="bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold px-4 py-2 flex items-center gap-2 disabled:opacity-50">
            <KeyRound size={14}/> {user.mfa_enabled ? "Re-enroll MFA" : "Send setup code"}
          </button>
        )}
        {phase === "sent" && (
          <div className="space-y-3">
            <div className="text-sm text-slate-700">A 6-digit code was sent to <strong>{user.email}</strong>.</div>
            {devCode && (
              <div className="bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">
                <strong>Dev mode:</strong> code is <code className="font-mono font-bold">{devCode}</code> (because no email provider is configured yet)
              </div>
            )}
            <input data-testid="mfa-code" value={code} onChange={(e)=>setCode(e.target.value)} placeholder="000000" maxLength={6}
              className="border border-slate-300 px-3 py-2 text-sm font-mono w-40 focus:border-blue-700 focus:outline-none"/>
            <div>
              <button data-testid="mfa-verify" onClick={verify} disabled={busy || code.length !== 6}
                className="bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold px-4 py-2 disabled:opacity-50">
                Verify & enable
              </button>
            </div>
          </div>
        )}
        {phase === "verified" && (
          <div className="text-sm text-green-800 bg-green-50 border border-green-200 px-3 py-2 flex items-center gap-2">
            <ShieldCheck size={14}/> MFA enabled successfully.
          </div>
        )}
        {err && <div className="mt-3 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}
      </div>
    </div>
  );
}
