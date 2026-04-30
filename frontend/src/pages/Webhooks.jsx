import React, { useEffect, useState, useCallback } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { Webhook, Plus, Trash2, RefreshCw, RotateCw, CheckCircle2, AlertTriangle, Clock, XCircle } from "lucide-react";

const STATUS_STYLES = {
  delivered: { cls: "bg-emerald-50 text-emerald-700 border-emerald-200", icon: <CheckCircle2 size={12}/> },
  pending:   { cls: "bg-blue-50 text-blue-700 border-blue-200", icon: <Clock size={12}/> },
  failed:    { cls: "bg-amber-50 text-amber-700 border-amber-200", icon: <AlertTriangle size={12}/> },
  dead:      { cls: "bg-rose-50 text-rose-700 border-rose-200", icon: <XCircle size={12}/> },
};

function StatusBadge({ status }) {
  const cfg = STATUS_STYLES[status] || STATUS_STYLES.pending;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold border uppercase tracking-wide ${cfg.cls}`} data-testid={`delivery-status-${status}`}>
      {cfg.icon} {status}
    </span>
  );
}

export default function Webhooks() {
  const [list, setList] = useState([]);
  const [stats, setStats] = useState({ pending: 0, delivered: 0, failed: 0, dead: 0 });
  const [deliveries, setDeliveries] = useState([]);
  const [filter, setFilter] = useState("");
  const [url, setUrl] = useState("");
  const [eventFilter, setEventFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const [{ data: subs }, { data: s }, { data: d }] = await Promise.all([
        api.get("/webhooks"),
        api.get("/webhooks/stats"),
        api.get(filter ? `/webhooks/deliveries?status_filter=${filter}` : "/webhooks/deliveries"),
      ]);
      setList(subs);
      setStats(s);
      setDeliveries(d);
    } catch (e) { logger.error("[webhooks]", e); }
  }, [filter]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [load]);

  const create = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      await api.post("/webhooks", {
        url,
        event_filter: eventFilter ? eventFilter.split(",").map(s => s.trim()).filter(Boolean) : null,
      });
      setUrl(""); setEventFilter(""); load();
    } catch (e2) { setErr(formatApiError(e2.response?.data?.detail) || e2.message); }
    finally { setBusy(false); }
  };

  const remove = async (id) => {
    try { await api.delete(`/webhooks/${id}`); load(); }
    catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
  };

  const retry = async (id) => {
    try { await api.post(`/webhooks/deliveries/${id}/retry`); load(); }
    catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
  };

  return (
    <div className="p-8 max-w-6xl" data-testid="webhooks-page">
      <div className="flex items-end justify-between mb-6">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Integrations</div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Outbound webhooks</h1>
          <p className="text-sm text-slate-600 mt-1 max-w-3xl">
            Durable delivery with HMAC-SHA256 signing in <code className="bg-slate-100 px-1">X-BiddingPlatform-Signature</code>.
            Failed deliveries retry with exponential backoff (30s → 2m → 10m → 1h → 6h) and dead-letter for forensic review.
          </p>
        </div>
        <button onClick={load} className="text-xs px-3 py-1.5 border border-slate-300 hover:bg-slate-50 inline-flex items-center gap-1" data-testid="wh-refresh">
          <RefreshCw size={12}/> Refresh
        </button>
      </div>

      {/* Stats KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-8" data-testid="wh-kpis">
        <Kpi label="Delivered" value={stats.delivered} accent="emerald"/>
        <Kpi label="Pending"   value={stats.pending}   accent="blue"/>
        <Kpi label="Failed"    value={stats.failed}    accent="amber"/>
        <Kpi label="Dead"      value={stats.dead}      accent="rose"/>
      </div>

      {/* Subscription form */}
      <form onSubmit={create} className="border border-slate-200 p-5 mb-6 grid grid-cols-1 md:grid-cols-3 gap-3 bg-white">
        <input data-testid="wh-url" required value={url} onChange={(e)=>setUrl(e.target.value)}
          placeholder="https://your-erp.example.com/webhook"
          className="md:col-span-2 border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none"/>
        <input data-testid="wh-filter" value={eventFilter} onChange={(e)=>setEventFilter(e.target.value)}
          placeholder="event.awarded, bid.place"
          className="border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none"/>
        <button data-testid="wh-create" disabled={busy} type="submit"
          className="md:col-span-3 bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold py-2 flex items-center justify-center gap-2 disabled:opacity-50">
          <Plus size={14}/> Create webhook
        </button>
      </form>
      {err && <div className="mb-3 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2" data-testid="wh-error">{err}</div>}

      {/* Subscriptions */}
      <h2 className="font-display text-lg font-bold mb-3 mt-6 flex items-center gap-2"><Webhook size={16} className="text-blue-700"/> Subscriptions</h2>
      <div className="border border-slate-200 mb-8 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr><th className="text-left px-5 py-3">URL</th><th className="text-left px-5 py-3">Filter</th><th className="px-5 py-3"></th></tr>
          </thead>
          <tbody>
            {list.length === 0 && <tr><td colSpan={3} className="px-5 py-10 text-center text-slate-500">No webhooks yet.</td></tr>}
            {list.map(s => (
              <tr key={s.id} className="border-t border-slate-100">
                <td className="px-5 py-3 break-all"><Webhook size={12} className="inline text-slate-500 mr-1"/> {s.url}</td>
                <td className="px-5 py-3 text-xs text-slate-600">{(s.event_filter || ["all"]).join(", ")}</td>
                <td className="px-5 py-3 text-right">
                  <button onClick={()=>remove(s.id)} className="text-xs px-3 py-1 border border-rose-300 text-rose-700 hover:bg-rose-50 inline-flex items-center gap-1" data-testid={`wh-delete-${s.id}`}>
                    <Trash2 size={12}/> Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Deliveries */}
      <div className="flex items-center justify-between mb-3">
        <h2 className="font-display text-lg font-bold flex items-center gap-2"><Clock size={16} className="text-slate-700"/> Recent deliveries</h2>
        <select value={filter} onChange={(e)=>setFilter(e.target.value)} className="border border-slate-300 px-2 py-1 text-sm" data-testid="wh-status-filter">
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="delivered">Delivered</option>
          <option value="failed">Failed</option>
          <option value="dead">Dead-lettered</option>
        </select>
      </div>
      <div className="border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr>
              <th className="text-left px-5 py-3">When</th>
              <th className="text-left px-5 py-3">Action</th>
              <th className="text-left px-5 py-3">URL</th>
              <th className="text-left px-5 py-3">Status</th>
              <th className="text-right px-5 py-3">Attempts</th>
              <th className="text-left px-5 py-3">Last error</th>
              <th className="px-5 py-3"></th>
            </tr>
          </thead>
          <tbody>
            {deliveries.length === 0 && <tr><td colSpan={7} className="px-5 py-10 text-center text-slate-500">No deliveries yet.</td></tr>}
            {deliveries.map(d => (
              <tr key={d.id} className="border-t border-slate-100" data-testid={`delivery-row-${d.id}`}>
                <td className="px-5 py-3 text-xs text-slate-500">{new Date(d.created_at).toLocaleString()}</td>
                <td className="px-5 py-3 font-mono text-xs">{d.action}</td>
                <td className="px-5 py-3 break-all text-xs">{d.url}</td>
                <td className="px-5 py-3"><StatusBadge status={d.status}/></td>
                <td className="px-5 py-3 text-right font-mono">{d.attempts}</td>
                <td className="px-5 py-3 text-xs text-rose-600 max-w-[200px] truncate" title={d.last_error || ""}>{d.last_error || "—"}</td>
                <td className="px-5 py-3 text-right">
                  {(d.status === "failed" || d.status === "dead") && (
                    <button onClick={()=>retry(d.id)} className="text-xs px-3 py-1 border border-blue-300 text-blue-700 hover:bg-blue-50 inline-flex items-center gap-1" data-testid={`wh-retry-${d.id}`}>
                      <RotateCw size={12}/> Retry
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Kpi({ label, value, accent }) {
  const colorMap = {
    emerald: "border-emerald-200 text-emerald-700",
    blue: "border-blue-200 text-blue-700",
    amber: "border-amber-200 text-amber-700",
    rose: "border-rose-200 text-rose-700",
  };
  return (
    <div className={`border ${colorMap[accent] || "border-slate-200"} bg-white p-4`} data-testid={`wh-kpi-${label.toLowerCase()}`}>
      <div className="text-[11px] uppercase tracking-widest font-semibold">{label}</div>
      <div className="text-3xl font-bold mt-1 font-mono">{value}</div>
    </div>
  );
}
