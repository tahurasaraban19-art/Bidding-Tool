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
