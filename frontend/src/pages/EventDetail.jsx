import React, { useCallback, useState, useEffect } from "react";
import { useParams, Link } from "react-router-dom";
import { useAuth, isBuyer, isSupplier } from "@/contexts/AuthContext";
import { ArrowLeft, Clock, Users2, AlertCircle, FileText, Zap } from "lucide-react";
import { api, formatApiError, API } from "@/lib/api";
import { logger } from "@/lib/logger";
import Countdown from "./event-detail/Countdown";
import LotPanel from "./event-detail/LotPanel";
import OverrideDialog from "./event-detail/OverrideDialog";
import useEventData, { BID_PULSE_MS } from "./event-detail/useEventData";
import getEventActions from "./event-detail/eventActions";

export default function EventDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const buyer = isBuyer(user);
  const supplier = isSupplier(user);
  const { ev, bids, err, busy, pulse, load, transition, submitBid } = useEventData(id);

  const [bidLot, setBidLot] = useState(null);
  const [bidAmt, setBidAmt] = useState("");
  const [bidLead, setBidLead] = useState("");
  const [overrideOpen, setOverrideOpen] = useState(null); // lotAward
  const [rawBids, setRawBids] = useState([]); // unmasked, for override candidate selection (buyer only, awarded)
  const [suppliersMap, setSuppliersMap] = useState({});
  const [actionErr, setActionErr] = useState("");

  // Fetch raw bids + supplier names once event is awarded (for override candidate list)
  useEffect(() => {
    if (!ev || !buyer || ev.status !== "awarded") return;
    (async () => {
      try {
        const [b, s] = await Promise.all([
          api.get(`/events/${id}/bids`),
          api.get("/suppliers"),
        ]);
        // Reconstruct flat bids from leaderboard with revealed supplier_company_id
        const flat = [];
        b.data.lots.forEach(lot => {
          lot.leaderboard.forEach(entry => {
            if (entry.supplier_company_id) {
              flat.push({
                lot_id: lot.lot_id,
                supplier_company_id: entry.supplier_company_id,
                amount: entry.amount,
              });
            }
          });
        });
        setRawBids(flat);
        const m = {}; s.data.forEach(x => { m[x.id] = x.name; });
        setSuppliersMap(m);
      } catch (e) {
        logger.error("[event] post-award fetch failed:", e);
      }
    })();
  }, [ev, id, buyer]);

  const onSubmitBid = useCallback(async (lot_id) => {
    const ok = await submitBid(lot_id, parseFloat(bidAmt), bidLead ? parseInt(bidLead) : null);
    if (ok) { setBidAmt(""); setBidLead(""); setBidLot(null); }
  }, [bidAmt, bidLead, submitBid]);

  const onProposeOverride = (lotAward) => setOverrideOpen(lotAward);
  const onDecideOverride = async (lotAward, decision) => {
    setActionErr("");
    try {
      await api.post(`/events/${id}/override/decide`, {
        lot_id: lotAward.lot_id,
        decision,
        note: "",
      });
      load();
    } catch (e) {
      setActionErr(formatApiError(e.response?.data?.detail) || e.message);
    }
  };

  if (!ev) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  const actions = buyer ? getEventActions(ev.status) : [];
  const hasExtensions = (ev.extensions_count || 0) > 0;
  const downloadAward = () => window.open(`${API}/events/${ev.id}/award-document.html`, "_blank");

  return (
    <div className="p-8 max-w-7xl" data-testid="event-detail-page">
      <Link to="/events" className="text-xs text-slate-500 hover:text-slate-900 flex items-center gap-1 mb-3">
        <ArrowLeft size={12} /> Back to events
      </Link>

      <div className="flex items-start justify-between gap-6 mb-6">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">{ev.auction_type} auction</div>
          <h1 className="font-display text-3xl font-bold tracking-tight" data-testid="event-title">{ev.title}</h1>
          {ev.description && <p className="text-sm text-slate-600 mt-1 max-w-2xl">{ev.description}</p>}
          <div className="flex items-center gap-3 mt-3 flex-wrap">
            <span className={`chip chip-${ev.status}`} data-testid="event-status">{ev.status}</span>
            <span className="text-xs text-slate-500"><Users2 size={12} className="inline mr-1" /> {ev.invited_supplier_company_ids?.length} invited</span>
            <span className="text-xs text-slate-500"><Clock size={12} className="inline mr-1" /> {ev.duration_minutes}min</span>
            {ev.extension_enabled && (
              <span className="text-[11px] uppercase tracking-widest text-amber-700 font-semibold flex items-center gap-1">
                <Zap size={12} /> Anti-snipe ON · trigger {ev.extension_trigger_seconds}s · extend {ev.extension_seconds}s
              </span>
            )}
            {hasExtensions && (
              <span className="text-[11px] uppercase tracking-widest text-amber-700 font-semibold">
                Extended ×{ev.extensions_count}
              </span>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {ev.status === "awarded" && buyer && (
            <button onClick={downloadAward} data-testid="download-award-doc"
              className="border border-slate-300 px-4 py-2 text-sm flex items-center gap-2 hover:bg-slate-50">
              <FileText size={14} /> Award document
            </button>
          )}
          {actions.map((a) => (
            <button
              key={a.key} data-testid={`action-${a.key}`} disabled={busy}
              onClick={() => transition(a.key)}
              className={`${a.color} text-white text-sm font-semibold px-4 py-2 flex items-center gap-2 disabled:opacity-60`}
            >
              <a.icon size={14} /> {a.label}
            </button>
          ))}
        </div>
      </div>

      {(err || actionErr) && (
        <div data-testid="event-error" className="mb-4 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2 flex items-center gap-2">
          <AlertCircle size={14} /> {err || actionErr}
        </div>
      )}

      {ev.status === "live" && (
        <div className="border border-green-300 bg-green-50 p-5 mb-6 flex items-center justify-between" data-testid="live-banner">
          <div>
            <div className="text-[11px] uppercase tracking-widest text-green-800 font-semibold">Live · time remaining</div>
            <div className="text-green-900 mt-1"><Countdown to={ev.ends_at} onExpire={load} /></div>
          </div>
          <div className="text-right text-xs text-green-800">
            Ends at<br /><span className="font-mono">{new Date(ev.ends_at).toLocaleString()}</span>
            {hasExtensions && <div className="mt-1 font-semibold">Auto-extended ×{ev.extensions_count}</div>}
          </div>
        </div>
      )}

      <div className="space-y-5">
        {ev.lots.map((lot, idx) => {
          const lotBids = bids?.lots.find((l) => l.lot_id === lot.id);
          const justUpdated = pulse[lot.id] && (Date.now() - pulse[lot.id] < BID_PULSE_MS);
          return (
            <LotPanel
              key={lot.id}
              ev={ev} lot={lot} lotIndex={idx} lotBids={lotBids}
              justUpdated={justUpdated} supplier={supplier} isBuyer={buyer} currentUserId={user?.id}
              bidLot={bidLot} bidAmt={bidAmt} bidLead={bidLead} busy={busy}
              onFocusLot={setBidLot}
              onAmtChange={setBidAmt}
              onLeadChange={setBidLead}
              onSubmit={onSubmitBid}
              onProposeOverride={onProposeOverride}
              onDecideOverride={onDecideOverride}
            />
          );
        })}
      </div>

      {overrideOpen && (
        <OverrideDialog
          event={ev} lotAward={overrideOpen} suppliers={suppliersMap} bids={rawBids}
          onClose={() => setOverrideOpen(null)}
          onDone={() => { setOverrideOpen(null); load(); }}
        />
      )}
    </div>
  );
}
