import React, { useState } from "react";
import { useNavigate, Link, useLocation } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { formatApiError } from "@/lib/api";
import { Gavel } from "lucide-react";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const loc = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      await login(email.trim().toLowerCase(), password);
      navigate(loc.state?.from || "/dashboard");
    } catch (e2) {
      setErr(formatApiError(e2.response?.data?.detail) || e2.message);
    } finally { setBusy(false); }
  };

  const quickFill = (em, pw) => { setEmail(em); setPassword(pw); };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-2">
      <div className="flex items-center justify-center p-8">
        <div className="w-full max-w-md" data-testid="login-form">
          <Link to="/" className="flex items-center gap-2 mb-10">
            <div className="w-9 h-9 bg-blue-700 flex items-center justify-center"><Gavel size={20} className="text-white"/></div>
            <div className="font-display text-xl font-bold tracking-tight">BiddingPlatform</div>
          </Link>
          <h1 className="font-display text-3xl font-bold tracking-tight mb-1">Sign in</h1>
          <p className="text-sm text-slate-600 mb-8">Access your sourcing workspace.</p>

          <form onSubmit={onSubmit} className="space-y-4">
            <div>
              <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Email</label>
              <input
                data-testid="login-email-input"
                type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none"
                placeholder="you@company.com"
              />
            </div>
            <div>
              <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Password</label>
              <input
                data-testid="login-password-input"
                type="password" required value={password} onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none"
                placeholder="••••••••"
              />
            </div>
            {err && <div data-testid="login-error" className="text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}
            <button
              data-testid="login-submit-button"
              type="submit" disabled={busy}
              className="w-full bg-blue-700 hover:bg-blue-800 disabled:opacity-60 text-white font-semibold py-2.5 text-sm transition-colors"
            >{busy ? "Signing in…" : "Sign in"}</button>
          </form>

          <div className="my-5 flex items-center gap-3 text-[11px] text-slate-400 uppercase tracking-widest">
            <div className="flex-1 h-px bg-slate-200"/> or <div className="flex-1 h-px bg-slate-200"/>
          </div>
          <button
            data-testid="google-signin"
            type="button"
            onClick={() => {
              // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
              const redirectUrl = window.location.origin + "/auth/callback";
              window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
            }}
            className="w-full border border-slate-300 hover:bg-slate-50 text-slate-800 font-semibold py-2.5 text-sm flex items-center justify-center gap-2"
          >
            <svg width="16" height="16" viewBox="0 0 48 48"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3c-1.6 4.7-6.1 8-11.3 8-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.9 1.2 8 3l5.7-5.7C34.5 6.5 29.5 4.5 24 4.5 12.7 4.5 3.5 13.7 3.5 25S12.7 45.5 24 45.5 44.5 36.3 44.5 25c0-1.5-.2-3-.4-4.5z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 16 19 13 24 13c3.1 0 5.9 1.2 8 3l5.7-5.7C34.5 6.5 29.5 4.5 24 4.5c-7.7 0-14.4 4.4-17.7 10.2z"/><path fill="#4CAF50" d="M24 45.5c5.3 0 10.2-2 13.9-5.3l-6.4-5.4c-2 1.5-4.6 2.4-7.5 2.4-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.6 41.1 16.2 45.5 24 45.5z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.4-2.3 4.4-4.3 5.8l6.4 5.4c-.5.5 6.6-4.8 6.6-14.2 0-1.5-.2-3-.4-4.5z"/></svg>
            Continue with Google
          </button>

          <div className="mt-6 text-sm text-slate-600">
            New here? <Link to="/register" data-testid="link-register" className="text-blue-700 font-semibold hover:underline">Create an account</Link>
          </div>

          <div className="mt-8 border-t border-slate-200 pt-5">
            <div className="text-[11px] uppercase tracking-widest text-slate-500 mb-2">Quick test logins</div>
            <div className="grid grid-cols-1 gap-2 text-xs">
              <button type="button" onClick={() => quickFill("admin@biddingplatform.com", "Admin@123")}
                className="text-left border border-slate-200 px-3 py-2 hover:bg-slate-50" data-testid="quick-admin">
                <span className="font-semibold text-blue-700">Platform Admin</span> · admin@biddingplatform.com
              </button>
              <button type="button" onClick={() => quickFill("buyer@acme.com", "Buyer@123")}
                className="text-left border border-slate-200 px-3 py-2 hover:bg-slate-50" data-testid="quick-buyer">
                <span className="font-semibold text-blue-700">Buyer (Acme Corp)</span> · buyer@acme.com
              </button>
              <button type="button" onClick={() => quickFill("supplier@globex.com", "Supplier@123")}
                className="text-left border border-slate-200 px-3 py-2 hover:bg-slate-50" data-testid="quick-supplier">
                <span className="font-semibold text-blue-700">Supplier (Globex)</span> · supplier@globex.com
              </button>
              <button type="button" onClick={() => quickFill("supplier@initech.com", "Supplier@123")}
                className="text-left border border-slate-200 px-3 py-2 hover:bg-slate-50" data-testid="quick-supplier-2">
                <span className="font-semibold text-blue-700">Supplier (Initech)</span> · supplier@initech.com
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="hidden lg:flex bg-slate-950 text-white p-12 flex-col justify-between">
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <Gavel size={16} /> Bidding Platform V3
        </div>
        <div>
          <div className="text-[11px] uppercase tracking-widest text-blue-400 mb-3">Controlled Sourcing</div>
          <h2 className="font-display text-4xl font-bold tracking-tight leading-tight">
            Run reverse auctions with governance, transparency, and an immutable audit trail.
          </h2>
          <div className="mt-10 grid grid-cols-3 gap-6 font-mono">
            <div><div className="text-3xl font-bold">99.9%</div><div className="text-[11px] uppercase tracking-widest text-slate-400">Availability</div></div>
            <div><div className="text-3xl font-bold">&lt;1.5s</div><div className="text-[11px] uppercase tracking-widest text-slate-400">Bid latency</div></div>
            <div><div className="text-3xl font-bold">7y+</div><div className="text-[11px] uppercase tracking-widest text-slate-400">Audit retention</div></div>
          </div>
        </div>
        <div className="text-[11px] text-slate-500">© BiddingPlatform · Phase 2 · Reverse + Forward + Savings</div>
      </div>
    </div>
  );
}
