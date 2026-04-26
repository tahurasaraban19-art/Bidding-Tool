import React, { useEffect, useState } from "react";
import { api, API } from "@/lib/api";
import { logger } from "@/lib/logger";
import {
  TrendingDown, TrendingUp, FileSpreadsheet, Printer,
  DollarSign, Activity, BadgePercent,
} from "lucide-react";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Cell,
} from "recharts";

function fmt(n, currency = "USD") {
  if (n == null) return "—";
  return new Intl.NumberFormat("en-US", { style: "currency", currency, maximumFractionDigits: 0 }).format(n);
}

function KpiTile({ label, value, sub, icon: Icon, accent, testId }) {
  return (
    <div className="border border-slate-200 p-5" data-testid={testId}>
      <div className="flex items-center justify-between">
        <div className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">{label}</div>
        {Icon && <Icon size={16} className={accent || "text-slate-400"} />}
      </div>
      <div className="mt-3 font-mono text-3xl font-bold tracking-tight">{value}</div>
      {sub && <div className="text-xs text-slate-500 mt-1">{sub}</div>}
    </div>
  );
}

export default function Savings() {
  const [data, setData] = useState(null);
  const [quarter, setQuarter] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/savings/summary");
        setData(data);
        if (data.by_quarter?.length) setQuarter(data.by_quarter[data.by_quarter.length - 1].quarter);
      } catch (err) {
        logger.error("[savings] load failed:", err);
      }
    })();
  }, []);

  if (!data) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  const downloadCsv = (q) => {
    const url = `${API}/savings/quarterly-report.csv${q ? `?quarter=${encodeURIComponent(q)}` : ""}`;
    window.open(url, "_blank");
  };

  const printReport = () => {
    window.open(`/savings/report${quarter ? `?q=${encodeURIComponent(quarter)}` : ""}`, "_blank");
  };

  const filtered = quarter ? data.events.filter(e => e.quarter === quarter) : data.events;

  return (
    <div className="p-8 max-w-7xl" data-testid="savings-page">
      <div className="flex items-end justify-between mb-6">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Procurement value</div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Savings dashboard</h1>
          <p className="text-sm text-slate-600 mt-1">Baseline-vs-awarded delta across all sourcing events. CFO-grade reporting.</p>
        </div>
        <div className="flex gap-2">
          <select
            data-testid="savings-quarter-filter"
            value={quarter}
            onChange={(e) => setQuarter(e.target.value)}
            className="border border-slate-300 px-3 py-2 text-sm bg-white"
          >
            <option value="">All quarters</option>
            {data.by_quarter.map(q => <option key={q.quarter} value={q.quarter}>{q.quarter}</option>)}
          </select>
          <button data-testid="export-csv-btn" onClick={() => downloadCsv(quarter)}
            className="border border-slate-300 px-4 py-2 text-sm flex items-center gap-2 hover:bg-slate-50">
            <FileSpreadsheet size={14} /> Export CSV
          </button>
          <button data-testid="print-report-btn" onClick={printReport}
            className="bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold px-4 py-2 flex items-center gap-2">
            <Printer size={14} /> CFO report
          </button>
        </div>
      </div>

      {/* KPI tiles */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
        <KpiTile label="Total events awarded" value={data.total_events} icon={Activity} accent="text-blue-700" testId="kpi-events" />
        <KpiTile label="Total baseline" value={fmt(data.total_baseline)} icon={DollarSign} accent="text-slate-700" testId="kpi-baseline" />
        <KpiTile label="Total awarded" value={fmt(data.total_final)} sub={`Across ${data.total_events} events`} icon={DollarSign} accent="text-slate-700" testId="kpi-final" />
        <KpiTile label="Net savings" value={fmt(data.total_savings)} sub={`${data.avg_savings_pct.toFixed(1)}% avg per event`} icon={TrendingDown} accent="text-green-700" testId="kpi-savings" />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
        <div className="border border-slate-200 lg:col-span-2 p-5">
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">Savings by quarter</div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_quarter} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="quarter" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`} />
                <Tooltip formatter={(v) => fmt(v)} />
                <Bar dataKey="baseline" name="Baseline" fill="#94a3b8" />
                <Bar dataKey="final" name="Final" fill="#1d4ed8" />
                <Bar dataKey="savings" name="Savings">
                  {data.by_quarter.map((q) => (
                    <Cell key={q.quarter} fill={q.savings >= 0 ? "#16a34a" : "#dc2626"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="border border-slate-200 p-5">
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold mb-3">By auction type</div>
          <div className="space-y-4 mt-2">
            {["reverse", "forward"].map(t => {
              const x = data.by_type[t];
              const Icon = t === "reverse" ? TrendingDown : TrendingUp;
              return (
                <div key={t} className="border-l-2 border-blue-700 pl-3">
                  <div className="flex items-center justify-between">
                    <div className="text-sm font-semibold capitalize flex items-center gap-2"><Icon size={14} className="text-blue-700" /> {t}</div>
                    <div className="text-[11px] text-slate-500 font-mono">{x.events} events</div>
                  </div>
                  <div className="font-mono text-xl font-bold mt-1">{fmt(x.savings)}</div>
                  <div className="text-[11px] text-slate-500 font-mono">Baseline {fmt(x.baseline)} → Final {fmt(x.final)}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Events table */}
      <div className="border border-slate-200">
        <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between">
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">
            Awarded events {quarter && <span className="text-blue-700">· {quarter}</span>}
          </div>
          <div className="text-xs text-slate-500 font-mono">{filtered.length} events</div>
        </div>
        <table className="w-full text-sm" data-testid="savings-events-table">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr>
              <th className="text-left px-5 py-3">Event</th>
              <th className="text-left px-5 py-3 hidden md:table-cell">Type</th>
              <th className="text-left px-5 py-3 hidden md:table-cell">Quarter</th>
              <th className="text-right px-5 py-3">Baseline</th>
              <th className="text-right px-5 py-3">Final</th>
              <th className="text-right px-5 py-3">Savings</th>
              <th className="text-right px-5 py-3">%</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 && <tr><td colSpan={7} className="px-5 py-10 text-center text-slate-500">No awarded events in this period.</td></tr>}
            {filtered.map((e, i) => (
              <tr key={e.event_id} className={i % 2 ? "bg-slate-50" : ""}>
                <td className="px-5 py-3 font-semibold">{e.title}</td>
                <td className="px-5 py-3 text-slate-600 hidden md:table-cell capitalize">{e.auction_type}</td>
                <td className="px-5 py-3 text-slate-600 hidden md:table-cell font-mono">{e.quarter}</td>
                <td className="px-5 py-3 text-right font-mono">{fmt(e.baseline_total, e.currency)}</td>
                <td className="px-5 py-3 text-right font-mono">{fmt(e.final_total, e.currency)}</td>
                <td className={`px-5 py-3 text-right font-mono font-bold ${e.savings >= 0 ? "text-green-700" : "text-rose-700"}`}>
                  {fmt(e.savings, e.currency)}
                </td>
                <td className="px-5 py-3 text-right font-mono">
                  <span className={`inline-flex items-center gap-1 ${e.savings_pct >= 0 ? "text-green-700" : "text-rose-700"}`}>
                    <BadgePercent size={12} /> {e.savings_pct.toFixed(2)}%
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
