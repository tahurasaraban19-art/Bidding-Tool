import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";

const fmt = (n, c = "USD") =>
  n == null ? "—" : new Intl.NumberFormat("en-US", { style: "currency", currency: c, maximumFractionDigits: 0 }).format(n);

export default function SavingsReport() {
  const [params] = useSearchParams();
  const quarter = params.get("q") || "";
  const [data, setData] = useState(null);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/savings/summary");
        setData(data);
        // auto-trigger print after a short delay
        setTimeout(() => window.print(), 600);
      } catch (err) {
        logger.error("[savings-report] load failed:", err);
      }
    })();
  }, []);

  if (!data) return <div style={{ padding: 40, fontFamily: "IBM Plex Sans" }}>Loading…</div>;

  const filtered = quarter ? data.events.filter(e => e.quarter === quarter) : data.events;
  const totals = filtered.reduce(
    (a, e) => ({
      baseline: a.baseline + e.baseline_total,
      final: a.final + e.final_total,
      savings: a.savings + e.savings,
    }),
    { baseline: 0, final: 0, savings: 0 },
  );
  const pct = totals.baseline ? (totals.savings / totals.baseline) * 100 : 0;
  const today = new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });

  return (
    <div style={{ background: "#fff", color: "#0a0a0a", padding: 40 }}>
      <style>{`
        body { background:#fff; }
        @media print {
          @page { margin: 16mm; }
          .no-print { display:none !important; }
        }
        .rep h1 { font-family:'Chivo',sans-serif; font-size:32px; letter-spacing:-0.01em; margin:0 0 4px; }
        .rep h2 { font-family:'Chivo',sans-serif; font-size:18px; letter-spacing:-0.01em; margin:32px 0 12px; }
        .rep .meta { color:#475569; font-size:13px; }
        .rep .kpi { border:1px solid #e2e8f0; padding:18px; }
        .rep table { width:100%; border-collapse:collapse; font-size:13px; }
        .rep th { font-size:10px; letter-spacing:0.12em; text-transform:uppercase; color:#475569; text-align:left; padding:10px 8px; border-bottom:1px solid #e2e8f0;}
        .rep td { padding:10px 8px; border-bottom:1px solid #f1f5f9; }
        .rep .right { text-align:right; font-family:'JetBrains Mono',monospace; }
        .rep .pos { color:#15803d; font-weight:700; }
        .rep .neg { color:#be123c; font-weight:700; }
      `}</style>
      <div className="rep" style={{ maxWidth: 820, margin: "0 auto" }}>
        <div className="no-print" style={{ marginBottom: 16, textAlign: "right" }}>
          <button onClick={() => window.print()} style={{ background: "#1d4ed8", color: "#fff", border: 0, padding: "8px 14px", fontWeight: 600 }}>
            Print / Save as PDF
          </button>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start" }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: "0.16em", textTransform: "uppercase", color: "#1d4ed8", fontWeight: 600 }}>
              Procurement savings — {quarter || "All periods"}
            </div>
            <h1>CFO Savings Report</h1>
            <div className="meta">Generated {today}</div>
          </div>
          <div style={{ textAlign: "right", fontSize: 11, color: "#64748b" }}>BIDDING PLATFORM V3<br />Bidding Platform · Procurement</div>
        </div>

        <h2>Executive summary</h2>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12 }}>
          <div className="kpi"><div style={{ fontSize: 10, letterSpacing: "0.12em", textTransform: "uppercase", color: "#475569" }}>Events</div>
            <div style={{ fontFamily: "JetBrains Mono,monospace", fontSize: 24, fontWeight: 700, marginTop: 6 }}>{filtered.length}</div></div>
          <div className="kpi"><div style={{ fontSize: 10, letterSpacing: "0.12em", textTransform: "uppercase", color: "#475569" }}>Baseline</div>
            <div style={{ fontFamily: "JetBrains Mono,monospace", fontSize: 24, fontWeight: 700, marginTop: 6 }}>{fmt(totals.baseline)}</div></div>
          <div className="kpi"><div style={{ fontSize: 10, letterSpacing: "0.12em", textTransform: "uppercase", color: "#475569" }}>Awarded</div>
            <div style={{ fontFamily: "JetBrains Mono,monospace", fontSize: 24, fontWeight: 700, marginTop: 6 }}>{fmt(totals.final)}</div></div>
          <div className="kpi"><div style={{ fontSize: 10, letterSpacing: "0.12em", textTransform: "uppercase", color: "#475569" }}>Net savings</div>
            <div className="pos" style={{ fontFamily: "JetBrains Mono,monospace", fontSize: 24, marginTop: 6 }}>{fmt(totals.savings)}<span style={{ fontSize: 12, marginLeft: 6 }}>({pct.toFixed(1)}%)</span></div></div>
        </div>

        <h2>Event-by-event</h2>
        <table>
          <thead>
            <tr><th>Event</th><th>Type</th><th>Quarter</th><th className="right">Baseline</th><th className="right">Awarded</th><th className="right">Savings</th></tr>
          </thead>
          <tbody>
            {filtered.map(e => (
              <tr key={e.event_id}>
                <td>{e.title}</td>
                <td style={{ textTransform: "capitalize" }}>{e.auction_type}</td>
                <td>{e.quarter}</td>
                <td className="right">{fmt(e.baseline_total, e.currency)}</td>
                <td className="right">{fmt(e.final_total, e.currency)}</td>
                <td className={`right ${e.savings >= 0 ? "pos" : "neg"}`}>{fmt(e.savings, e.currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div style={{ marginTop: 32, fontSize: 10, color: "#94a3b8", borderTop: "1px solid #e2e8f0", paddingTop: 12 }}>
          Generated from authoritative auction outcomes and the immutable audit log. Override decisions are reflected in the awarded amount.
        </div>
      </div>
    </div>
  );
}
