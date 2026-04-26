import React, { useCallback, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useAuth, isBuyer, isSupplier } from "@/contexts/AuthContext";
import { ArrowLeft, Clock, Users2, AlertCircle } from "lucide-react";
import Countdown from "./event-detail/Countdown";
import LotPanel from "./event-detail/LotPanel";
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

  const onSubmitBid = useCallback(async (lot_id) => {
    const ok = await submitBid(lot_id, parseFloat(bidAmt), bidLead ? parseInt(bidLead) : null);
    if (ok) { setBidAmt(""); setBidLead(""); setBidLot(null); }
  }, [bidAmt, bidLead, submitBid]);

  if (!ev) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  const actions = buyer ? getEventActions(ev.status) : [];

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
          <div className="flex items-center gap-3 mt-3">
            <span className={`chip chip-${ev.status}`} data-testid="event-status">{ev.status}</span>
            <span className="text-xs text-slate-500"><Users2 size={12} className="inline mr-1" /> {ev.invited_supplier_company_ids?.length} invited</span>
            <span className="text-xs text-slate-500"><Clock size={12} className="inline mr-1" /> {ev.duration_minutes}min</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {actions.map((a) => (
            <button
              key={a.key}
              data-testid={`action-${a.key}`}
              disabled={busy}
              onClick={() => transition(a.key)}
              className={`${a.color} text-white text-sm font-semibold px-4 py-2 flex items-center gap-2 disabled:opacity-60`}
            >
              <a.icon size={14} /> {a.label}
            </button>
          ))}
        </div>
      </div>

      {err && (
        <div data-testid="event-error" className="mb-4 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2 flex items-center gap-2">
          <AlertCircle size={14} /> {err}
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
              justUpdated={justUpdated} supplier={supplier}
              bidLot={bidLot} bidAmt={bidAmt} bidLead={bidLead} busy={busy}
              onFocusLot={setBidLot}
              onAmtChange={setBidAmt}
              onLeadChange={setBidLead}
              onSubmit={onSubmitBid}
            />
          );
        })}
      </div>
    </div>
  );
}
