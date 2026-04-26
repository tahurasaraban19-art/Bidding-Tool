import React, { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { useAuth } from "@/contexts/AuthContext";
import { CreditCard, CheckCircle2 } from "lucide-react";

export default function Pricing() {
  const { user } = useAuth();
  const [plans, setPlans] = useState([]);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    (async () => {
      try { const { data } = await api.get("/billing/plans"); setPlans(data); }
      catch (e) { logger.error("[pricing]", e); }
    })();
  }, []);

  const buy = async (id) => {
    setBusy(id); setErr("");
    try {
      const { data } = await api.post("/billing/checkout", { plan_id: id, origin_url: window.location.origin });
      window.location.href = data.url;
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail) || e.message);
    } finally { setBusy(""); }
  };

  return (
    <div className="p-8 max-w-5xl" data-testid="pricing-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Plans</div>
      <h1 className="font-display text-3xl font-bold tracking-tight">Pricing</h1>
      <p className="text-sm text-slate-600 mt-1 mb-8">Buyer subscription plans. Upgrade for unlimited events, advanced analytics, and SSO.</p>
      {err && <div className="mb-3 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {plans.map(p => (
          <div key={p.id} className="border border-slate-200 p-6" data-testid={`plan-${p.id}`}>
            <div className="text-[11px] uppercase tracking-widest text-blue-700 font-semibold">Plan</div>
            <h2 className="font-display text-2xl font-bold tracking-tight mt-1">{p.name}</h2>
            <div className="mt-4 font-mono text-4xl font-bold">${p.amount.toFixed(2)}<span className="text-sm text-slate-500 font-normal"> /month</span></div>
            <ul className="mt-5 space-y-2 text-sm">
              {(p.id === "buyer_pro" ? ["Unlimited events", "Savings dashboard", "CSV exports", "Audit log"] : ["Everything in Pro", "Advanced analytics", "Override governance", "Anti-gaming controls", "Outbound webhooks", "Priority support"]).map(f => (
                <li key={f} className="flex items-center gap-2 text-slate-700"><CheckCircle2 size={14} className="text-green-700" /> {f}</li>
              ))}
            </ul>
            <button data-testid={`buy-${p.id}`} onClick={() => buy(p.id)} disabled={busy === p.id || !user}
              className="mt-6 w-full bg-blue-700 hover:bg-blue-800 text-white font-semibold py-2.5 text-sm flex items-center justify-center gap-2 disabled:opacity-50">
              <CreditCard size={14} /> {busy === p.id ? "Redirecting…" : "Subscribe"}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
