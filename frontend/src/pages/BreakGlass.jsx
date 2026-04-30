import React, { useEffect, useState, useCallback } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { ShieldOff, AlertTriangle, History, Eye } from "lucide-react";

/**
 * Platform-admin only page to perform an *audited* break-glass identity reveal
 * for a chosen event. Suppliers are revealed only after a justification of at
 * least 30 characters is captured and the action is chained into the audit log.
 */
export default function BreakGlass() {
  const [events, setEvents] = useState([]);
  const [eventId, setEventId] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [reveal, setReveal] = useState(null);
  const [history, setHistory] = useState([]);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/events");
        setEvents(data);
      } catch (e) { logger.error("[break-glass] list events", e); }
    })();
  }, []);

  const loadHistory = useCallback(async (id) => {
    if (!id) { setHistory([]); return; }
    try {
      const { data } = await api.get(`/events/${id}/break-glass`);
      setHistory(data);
    } catch (e) { logger.error("[break-glass] load history", e); setHistory([]); }
  }, []);

  useEffect(() => { loadHistory(eventId); }, [eventId, loadHistory]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr(""); setReveal(null);
    try {
      const { data } = await api.post(`/events/${eventId}/break-glass`, { reason });
      setReveal(data);
      setReason("");
      loadHistory(eventId);
    } catch (e2) {
      setErr(formatApiError(e2.response?.data?.detail) || e2.message);
    } finally { setBusy(false); }
  };

  return (
    <div className="p-8 max-w-5xl" data-testid="break-glass-page">
      <div className="text-[11px] uppercase tracking-widest text-rose-700 font-semibold">Break-glass · Platform admin only</div>
      <h1 className="font-display text-3xl font-bold tracking-tight">Reveal masked supplier identities</h1>
      <p className="text-sm text-slate-600 mt-2 max-w-3xl">
        Lifts the supplier identity mask for an event during an active investigation.
        Every reveal is permanently chained into the tamper-evident audit log and
        the buyer tenant's admins are notified by email. Use only when required by
        compliance, legal, or fraud-investigation procedures.
      </p>

      <div className="mt-5 mb-8 border-l-4 border-amber-500 bg-amber-50 px-4 py-3 text-sm text-amber-800 flex gap-2 items-start">
        <AlertTriangle size={16} className="mt-0.5 shrink-0"/>
        <div>
          <b>You are about to perform a sensitive action.</b> Provide a clear, auditable
          justification (≥ 30 characters). This action cannot be hidden — it appears in
          the buyer tenant's audit log and the email log.
        </div>
      </div>

      <form onSubmit={submit} className="border border-slate-200 p-6 bg-white space-y-4">
        <div>
          <label className="block text-xs font-semibold uppercase tracking-widest text-slate-500 mb-1">Event</label>
          <select required value={eventId} onChange={(e)=>setEventId(e.target.value)} data-testid="bg-event-select"
            className="w-full border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none">
            <option value="">— Select an event —</option>
            {events.map(ev => (
              <option key={ev.id} value={ev.id}>{ev.title} · {ev.status}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-semibold uppercase tracking-widest text-slate-500 mb-1">
            Justification ({reason.length}/30 minimum)
          </label>
          <textarea required minLength={30} maxLength={500} rows={4} value={reason} onChange={(e)=>setReason(e.target.value)}
            data-testid="bg-reason"
            placeholder="e.g. Compliance requested supplier identities for fraud audit case CASE-1234 because of suspected collusion patterns observed on 2026-01-22."
            className="w-full border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none font-mono"/>
        </div>

        <div className="flex items-center justify-between">
          <p className="text-xs text-slate-500">This action notifies all buyer admins for the event tenant.</p>
          <button type="submit" disabled={busy || reason.length < 30 || !eventId} data-testid="bg-submit"
            className="bg-rose-700 hover:bg-rose-800 text-white text-sm font-semibold px-5 py-2 inline-flex items-center gap-2 disabled:opacity-50">
            <ShieldOff size={14}/> Reveal supplier identities
          </button>
        </div>
        {err && <div className="text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2" data-testid="bg-error">{err}</div>}
      </form>

      {reveal && (
        <div className="mt-6 border border-emerald-300 bg-emerald-50 p-5" data-testid="bg-result">
          <div className="flex items-center gap-2 text-emerald-800 font-semibold mb-3">
            <Eye size={16}/> Identities revealed (reveal id <span className="font-mono">{reveal.reveal_id}</span>)
          </div>
          {reveal.suppliers.length === 0 ? (
            <p className="text-sm text-emerald-800">No suppliers were invited to this event.</p>
          ) : (
            <table className="w-full text-sm">
              <thead className="text-[11px] uppercase tracking-widest text-emerald-700">
                <tr><th className="text-left py-2">Supplier</th><th className="text-left py-2">Categories</th><th className="text-left py-2">Service areas</th></tr>
              </thead>
              <tbody>
                {reveal.suppliers.map(s => (
                  <tr key={s.id} className="border-t border-emerald-200">
                    <td className="py-2"><div className="font-semibold">{s.name}</div><div className="text-xs font-mono text-emerald-700">{s.id}</div></td>
                    <td className="py-2 text-xs">{(s.categories || []).join(", ")}</td>
                    <td className="py-2 text-xs">{(s.service_areas || []).join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {eventId && (
        <>
          <h2 className="font-display text-lg font-bold mt-8 mb-3 flex items-center gap-2"><History size={16}/> Reveal history for this event</h2>
          <div className="border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
                <tr><th className="text-left px-5 py-3">When</th><th className="text-left px-5 py-3">Actor</th><th className="text-left px-5 py-3">Reason</th><th className="text-right px-5 py-3">Suppliers revealed</th></tr>
              </thead>
              <tbody>
                {history.length === 0 && <tr><td colSpan={4} className="px-5 py-8 text-center text-slate-500">No prior reveals on this event.</td></tr>}
                {history.map(h => (
                  <tr key={h.id} className="border-t border-slate-100" data-testid={`bg-history-${h.id}`}>
                    <td className="px-5 py-3 text-xs text-slate-500">{new Date(h.created_at).toLocaleString()}</td>
                    <td className="px-5 py-3 text-sm">{h.actor_email}</td>
                    <td className="px-5 py-3 text-sm max-w-md">{h.reason}</td>
                    <td className="px-5 py-3 text-right font-mono">{h.revealed_supplier_ids?.length || 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
