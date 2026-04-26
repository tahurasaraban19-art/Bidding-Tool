import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";
import { ShieldAlert, Activity } from "lucide-react";

export default function AntiGaming() {
  const [data, setData] = useState(null);
  useEffect(() => {
    (async () => {
      try { const { data } = await api.get("/anti-gaming/summary"); setData(data); }
      catch (e) { logger.error("[anti-gaming]", e); }
    })();
  }, []);
  if (!data) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  return (
    <div className="p-8 max-w-7xl" data-testid="anti-gaming-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Trust & Safety</div>
      <h1 className="font-display text-3xl font-bold tracking-tight mb-6">Anti-gaming</h1>

      <h2 className="font-display text-lg font-bold mb-3 flex items-center gap-2"><ShieldAlert size={16} className="text-amber-700"/> Suspicious shared-IP clusters</h2>
      <div className="border border-slate-200 mb-8">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr><th className="text-left px-5 py-3">IP</th><th className="text-right px-5 py-3">Distinct suppliers</th><th className="text-right px-5 py-3">Total bids</th></tr>
          </thead>
          <tbody>
            {data.shared_ip_clusters.length === 0 && <tr><td colSpan={3} className="px-5 py-8 text-center text-slate-500">No suspicious clusters detected. ✅</td></tr>}
            {data.shared_ip_clusters.map(r => (
              <tr key={r.ip} className="border-t border-slate-100">
                <td className="px-5 py-2 font-mono">{r.ip}</td>
                <td className="px-5 py-2 text-right font-mono font-bold text-amber-700">{r.supplier_count}</td>
                <td className="px-5 py-2 text-right font-mono">{r.total_bids}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 className="font-display text-lg font-bold mb-3 flex items-center gap-2"><Activity size={16} className="text-blue-700"/> Most active bidders (30d)</h2>
      <div className="border border-slate-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr><th className="text-left px-5 py-3">Supplier ID</th><th className="text-right px-5 py-3">Bid events</th></tr>
          </thead>
          <tbody>
            {data.top_bidders_30d.length === 0 && <tr><td colSpan={2} className="px-5 py-8 text-center text-slate-500">No bid events in last 30 days.</td></tr>}
            {data.top_bidders_30d.map(r => (
              <tr key={r.supplier_company_id} className="border-t border-slate-100">
                <td className="px-5 py-2 font-mono text-xs">{r.supplier_company_id}</td>
                <td className="px-5 py-2 text-right font-mono font-bold">{r.bids}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
