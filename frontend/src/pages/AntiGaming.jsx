import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";
import { ShieldAlert, Activity, Zap, GitMerge, AlertTriangle } from "lucide-react";

const LEVEL_STYLES = {
  high: "bg-rose-50 text-rose-700 border-rose-300",
  medium: "bg-amber-50 text-amber-700 border-amber-300",
  low: "bg-emerald-50 text-emerald-700 border-emerald-300",
};

function ScoreBadge({ level, score }) {
  const cls = LEVEL_STYLES[level] || LEVEL_STYLES.low;
  return (
    <span data-testid={`score-badge-${level}`} className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs font-semibold border ${cls}`}>
      {level.toUpperCase()} · {score}
    </span>
  );
}

function EmptyRow({ cols, message }) {
  return (
    <tr><td colSpan={cols} className="px-5 py-8 text-center text-slate-500 text-sm">{message}</td></tr>
  );
}

export default function AntiGaming() {
  const [data, setData] = useState(null);
  const [legacy, setLegacy] = useState(null);
  const [days, setDays] = useState(30);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [{ data: c }, { data: l }] = await Promise.all([
        api.get(`/anti-gaming/collusion?days=${days}`),
        api.get("/anti-gaming/summary"),
      ]);
      setData(c);
      setLegacy(l);
    } catch (e) { logger.error("[anti-gaming]", e); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [days]);

  if (loading || !data) return <div className="p-8 text-sm text-slate-500" data-testid="anti-gaming-loading">Loading collusion analytics…</div>;

  const counts = {
    sharedIp: data.shared_ip_clusters.length,
    burst: data.burst_velocity.length,
    tight: data.tight_spreads.length,
    high: data.supplier_scores.filter(s => s.level === "high").length,
  };

  return (
    <div className="p-8 max-w-7xl" data-testid="anti-gaming-page">
      <div className="flex items-end justify-between mb-6">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Trust & Safety</div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Collusion analytics</h1>
          <p className="text-sm text-slate-600 mt-1">Live signals from bid telemetry over the last <b>{data.window_days}</b> days.</p>
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs text-slate-500">Window</label>
          <select data-testid="window-select" value={days} onChange={(e)=>setDays(Number(e.target.value))} className="border border-slate-300 px-2 py-1 text-sm">
            <option value={7}>7 days</option>
            <option value={30}>30 days</option>
            <option value={90}>90 days</option>
          </select>
        </div>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3 mb-8" data-testid="anti-gaming-kpis">
        <Kpi icon={<ShieldAlert size={14}/>} label="Shared-IP clusters" value={counts.sharedIp} accent="amber"/>
        <Kpi icon={<Zap size={14}/>} label="Burst-velocity bidders" value={counts.burst} accent="rose"/>
        <Kpi icon={<GitMerge size={14}/>} label="Tight winning spreads" value={counts.tight} accent="blue"/>
        <Kpi icon={<AlertTriangle size={14}/>} label="High-risk suppliers" value={counts.high} accent="rose"/>
      </div>

      {/* High-risk supplier table */}
      <Section title="Supplier risk scoreboard" icon={<AlertTriangle size={16} className="text-rose-700"/>}>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr>
              <th className="text-left px-5 py-3">Supplier</th>
              <th className="text-left px-5 py-3">Risk level</th>
              <th className="text-right px-5 py-3">Score</th>
            </tr>
          </thead>
          <tbody>
            {data.supplier_scores.length === 0 && <EmptyRow cols={3} message="No risk signals detected. ✅"/>}
            {data.supplier_scores.map(s => (
              <tr key={s.supplier_company_id} className="border-t border-slate-100" data-testid={`supplier-row-${s.supplier_company_id}`}>
                <td className="px-5 py-3"><div className="font-semibold">{s.name}</div><div className="text-xs text-slate-500 font-mono">{s.supplier_company_id}</div></td>
                <td className="px-5 py-3"><ScoreBadge level={s.level} score={s.score}/></td>
                <td className="px-5 py-3 text-right font-mono font-bold">{s.score}/100</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title="Shared-IP clusters" icon={<ShieldAlert size={16} className="text-amber-700"/>}>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr><th className="text-left px-5 py-3">IP address</th><th className="text-right px-5 py-3">Distinct suppliers</th><th className="text-right px-5 py-3">Total bid attempts</th></tr>
          </thead>
          <tbody>
            {data.shared_ip_clusters.length === 0 && <EmptyRow cols={3} message="No shared-IP clusters detected."/>}
            {data.shared_ip_clusters.map(r => (
              <tr key={r.ip} className="border-t border-slate-100">
                <td className="px-5 py-2 font-mono">{r.ip || "—"}</td>
                <td className="px-5 py-2 text-right font-mono font-bold text-amber-700">{r.supplier_count}</td>
                <td className="px-5 py-2 text-right font-mono">{r.total_bids}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title="Burst-velocity bidders" icon={<Zap size={16} className="text-rose-700"/>}>
        <p className="text-xs text-slate-500 px-5 pt-3">≥ 5 bids inside a 5-second window from the same supplier on the same event.</p>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr><th className="text-left px-5 py-3">Supplier</th><th className="text-right px-5 py-3">Burst windows</th><th className="text-right px-5 py-3">Max bids in 5s</th></tr>
          </thead>
          <tbody>
            {data.burst_velocity.length === 0 && <EmptyRow cols={3} message="No burst patterns observed."/>}
            {data.burst_velocity.map(r => (
              <tr key={r.supplier_company_id} className="border-t border-slate-100">
                <td className="px-5 py-2 font-mono text-xs">{r.supplier_company_id}</td>
                <td className="px-5 py-2 text-right font-mono">{r.burst_windows}</td>
                <td className="px-5 py-2 text-right font-mono font-bold text-rose-700">{r.max_burst}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title="Tight winning spreads (≤ 0.5%)" icon={<GitMerge size={16} className="text-blue-700"/>}>
        <p className="text-xs text-slate-500 px-5 pt-3">Awarded lots where winner and runner-up are within 0.5% — a possible bid-shading signal.</p>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr><th className="text-left px-5 py-3">Event</th><th className="text-right px-5 py-3">Winner</th><th className="text-right px-5 py-3">Runner-up</th><th className="text-right px-5 py-3">Gap</th></tr>
          </thead>
          <tbody>
            {data.tight_spreads.length === 0 && <EmptyRow cols={4} message="No tight spreads detected."/>}
            {data.tight_spreads.map((r, i) => (
              <tr key={`${r.event_id}-${r.lot_id}-${i}`} className="border-t border-slate-100">
                <td className="px-5 py-2"><div className="font-semibold">{r.title}</div><div className="text-xs text-slate-500 font-mono">{r.lot_id}</div></td>
                <td className="px-5 py-2 text-right font-mono">${r.winning_amount.toFixed(2)}</td>
                <td className="px-5 py-2 text-right font-mono">${r.second_best_amount.toFixed(2)}</td>
                <td className="px-5 py-2 text-right font-mono font-bold">{r.gap_pct}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      {legacy && (
        <Section title="Most active bidders (legacy view)" icon={<Activity size={16} className="text-slate-700"/>}>
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
              <tr><th className="text-left px-5 py-3">Supplier</th><th className="text-right px-5 py-3">Bid events</th></tr>
            </thead>
            <tbody>
              {legacy.top_bidders_30d.length === 0 && <EmptyRow cols={2} message="No bid events in the last 30 days."/>}
              {legacy.top_bidders_30d.map(r => (
                <tr key={r.supplier_company_id} className="border-t border-slate-100">
                  <td className="px-5 py-2 font-mono text-xs">{r.supplier_company_id}</td>
                  <td className="px-5 py-2 text-right font-mono font-bold">{r.bids}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      )}
    </div>
  );
}

function Kpi({ icon, label, value, accent }) {
  const accentMap = {
    amber: "border-amber-200 text-amber-700",
    rose: "border-rose-200 text-rose-700",
    blue: "border-blue-200 text-blue-700",
  };
  return (
    <div className={`border ${accentMap[accent] || "border-slate-200"} bg-white p-4`} data-testid={`kpi-${label.replace(/\s+/g, "-").toLowerCase()}`}>
      <div className="text-[11px] uppercase tracking-widest font-semibold flex items-center gap-1">{icon} {label}</div>
      <div className="text-3xl font-bold mt-1">{value}</div>
    </div>
  );
}

function Section({ title, icon, children }) {
  return (
    <>
      <h2 className="font-display text-lg font-bold mb-3 mt-6 flex items-center gap-2">{icon} {title}</h2>
      <div className="border border-slate-200 mb-4 bg-white">{children}</div>
    </>
  );
}
