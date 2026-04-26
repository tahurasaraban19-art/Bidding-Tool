import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";
import { TrendingDown, Award, ShieldAlert, Trophy, Activity } from "lucide-react";

function StatusDot({ status }) {
  const c = status === "green" ? "bg-green-600" : status === "amber" ? "bg-amber-500" : "bg-rose-600";
  return <span className={`inline-block w-2 h-2 rounded-full ${c}`} />;
}

export default function AdvancedAnalytics() {
  const [targets, setTargets] = useState(null);
  const [scorecards, setScorecards] = useState(null);
  const [overrideRate, setOverrideRate] = useState(null);

  useEffect(() => {
    (async () => {
      try {
        const [t, s, o] = await Promise.all([
          api.get("/analytics/savings-targets"),
          api.get("/analytics/supplier-scorecards"),
          api.get("/analytics/override-rate"),
        ]);
        setTargets(t.data); setScorecards(s.data); setOverrideRate(o.data);
      } catch (e) { logger.error("[analytics]", e); }
    })();
  }, []);

  if (!targets || !scorecards || !overrideRate) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  return (
    <div className="p-8 max-w-7xl" data-testid="advanced-analytics-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Advanced</div>
      <h1 className="font-display text-3xl font-bold tracking-tight mb-6">Analytics</h1>

      <h2 className="font-display text-lg font-bold mt-4 mb-3 flex items-center gap-2"><TrendingDown size={16} className="text-green-700"/> Savings target tracker</h2>
      <div className="border border-slate-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr>
              <th className="text-left px-5 py-3">Quarter</th>
              <th className="text-right px-5 py-3">Baseline</th>
              <th className="text-right px-5 py-3">Target (10%)</th>
              <th className="text-right px-5 py-3">Savings</th>
              <th className="text-right px-5 py-3">% of target</th>
              <th className="text-left px-5 py-3">Status</th>
            </tr>
          </thead>
          <tbody>
            {targets.quarters.length === 0 && <tr><td colSpan={6} className="px-5 py-10 text-center text-slate-500">No data yet.</td></tr>}
            {targets.quarters.map(q => (
              <tr key={q.quarter} className="border-t border-slate-100">
                <td className="px-5 py-3 font-mono">{q.quarter}</td>
                <td className="px-5 py-3 text-right font-mono">${q.baseline.toLocaleString()}</td>
                <td className="px-5 py-3 text-right font-mono">${q.target.toLocaleString()}</td>
                <td className="px-5 py-3 text-right font-mono font-bold">${q.savings.toLocaleString()}</td>
                <td className="px-5 py-3 text-right font-mono font-bold">{q.achieved_pct}%</td>
                <td className="px-5 py-3 capitalize"><StatusDot status={q.status}/> <span className="ml-2 text-slate-700">{q.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-8">
        <div className="border border-slate-200 p-5 lg:col-span-1">
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3 flex items-center gap-2"><ShieldAlert size={14}/> Override governance</div>
          <div className="font-mono text-3xl font-bold mt-1">{overrideRate.override_rate_pct}%</div>
          <div className="text-xs text-slate-500 mt-1">{overrideRate.approved_overrides} approved · {overrideRate.rejected_overrides} rejected · {overrideRate.proposed} proposed</div>
          <div className="text-[11px] text-slate-400 mt-3">Across {overrideRate.total_awarded_lots} awarded lots</div>
        </div>
        <div className="border border-slate-200 p-5 lg:col-span-2">
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3 flex items-center gap-2"><Trophy size={14}/> Supplier scorecards</div>
          <table className="w-full text-sm">
            <thead className="text-[11px] uppercase tracking-widest text-slate-500">
              <tr>
                <th className="text-left py-2">Supplier</th>
                <th className="text-right py-2">Invitations</th>
                <th className="text-right py-2">Wins</th>
                <th className="text-right py-2">Win rate</th>
                <th className="text-right py-2">Awarded $</th>
              </tr>
            </thead>
            <tbody>
              {scorecards.scorecards.length === 0 && <tr><td colSpan={5} className="py-6 text-center text-slate-500">No scorecards yet.</td></tr>}
              {scorecards.scorecards.map(s => (
                <tr key={s.supplier_id} className="border-t border-slate-100">
                  <td className="py-2"><div className="font-semibold">{s.name}</div><div className="text-xs text-slate-500">{(s.categories || []).join(", ") || "—"}</div></td>
                  <td className="py-2 text-right font-mono">{s.invitations}</td>
                  <td className="py-2 text-right font-mono font-bold">{s.wins}</td>
                  <td className="py-2 text-right font-mono">{s.win_rate_pct}%</td>
                  <td className="py-2 text-right font-mono">${s.amount_won.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
