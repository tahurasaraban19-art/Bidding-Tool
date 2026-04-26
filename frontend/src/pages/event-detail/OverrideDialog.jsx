import React, { useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { ShieldAlert, X } from "lucide-react";

export default function OverrideDialog({ event, lotAward, suppliers, bids, onClose, onDone }) {
  const [proposed, setProposed] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  // Get bidders for this lot, excluding the auto-winner
  const lotBids = bids.filter(b => b.lot_id === lotAward.lot_id);
  const candidateMap = {};
  lotBids.forEach(b => {
    if (!candidateMap[b.supplier_company_id] || b.amount < candidateMap[b.supplier_company_id].amount) {
      candidateMap[b.supplier_company_id] = b;
    }
  });
  const candidates = Object.entries(candidateMap)
    .filter(([sid]) => sid !== lotAward.auto_winner_supplier_company_id)
    .map(([sid, b]) => ({ supplier_id: sid, amount: b.amount, name: suppliers[sid] || sid.slice(0, 8) }));

  const submit = async () => {
    setBusy(true); setErr("");
    try {
      await api.post(`/events/${event.id}/override/propose`, {
        lot_id: lotAward.lot_id,
        proposed_winner_supplier_company_id: proposed,
        reason,
      });
      onDone();
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail) || e.message);
    } finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} className="bg-white border border-slate-200 max-w-lg w-full" data-testid="override-dialog">
        <div className="flex items-center justify-between px-5 py-3 border-b border-slate-200">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldAlert size={16} className="text-amber-700" /> Propose award override
          </div>
          <button onClick={onClose} className="p-1 hover:bg-slate-100"><X size={16} /></button>
        </div>
        <div className="p-5 space-y-4 text-sm">
          <div className="bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">
            <strong>Governance:</strong> An override must be approved by an independent approver (not the proposer). The reason and variance are captured in the audit log and CFO report.
          </div>
          <div>
            <div className="text-xs uppercase tracking-wider text-slate-600 font-semibold mb-1">Lot</div>
            <div className="font-semibold">{lotAward.lot_name}</div>
            <div className="text-xs text-slate-500">Auto winner: <span className="font-mono">{event.currency} {lotAward.auto_winner_amount?.toFixed(2)}</span></div>
          </div>
          <div>
            <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Proposed alternative winner</label>
            <select data-testid="override-supplier" value={proposed} onChange={(e) => setProposed(e.target.value)}
              className="mt-1 w-full border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none">
              <option value="">Choose supplier…</option>
              {candidates.map(c => (
                <option key={c.supplier_id} value={c.supplier_id}>
                  {c.name} — {event.currency} {c.amount.toFixed(2)}
                </option>
              ))}
            </select>
            {candidates.length === 0 && (
              <div className="text-xs text-slate-500 mt-1">No alternative bids available for this lot.</div>
            )}
          </div>
          <div>
            <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Reason (min 10 chars)</label>
            <textarea data-testid="override-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
              placeholder="Explain why the auto-winner is being overridden (e.g. quality, lead time, certifications)…"
              className="mt-1 w-full border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none" />
          </div>
          {err && <div className="text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}
        </div>
        <div className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3">
          <button onClick={onClose} className="border border-slate-300 px-4 py-2 text-sm hover:bg-slate-50">Cancel</button>
          <button data-testid="override-submit" onClick={submit} disabled={busy || !proposed || reason.length < 10}
            className="bg-amber-700 hover:bg-amber-800 text-white text-sm font-semibold px-4 py-2 disabled:opacity-50">
            {busy ? "Submitting…" : "Propose override"}
          </button>
        </div>
      </div>
    </div>
  );
}
