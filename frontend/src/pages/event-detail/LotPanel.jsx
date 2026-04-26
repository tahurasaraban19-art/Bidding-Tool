import React from "react";
import { Trophy, ShieldAlert, CheckCircle2, XCircle } from "lucide-react";
import BidForm from "./BidForm";
import Leaderboard from "./Leaderboard";

function AwardBanner({ ev, lotId, isBuyer, onProposeOverride, onDecideOverride, currentUserId }) {
  if (ev.status !== "awarded" || !ev.award) return null;
  const a = ev.award.lots.find((x) => x.lot_id === lotId);
  if (!a || !a.winning_amount) {
    return <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 text-sm text-slate-600">No winner — no qualifying bids.</div>;
  }
  const ov = a.override;
  const overrideApproved = ov && ov.decision === "approved";

  return (
    <div className="px-5 py-3 bg-indigo-50 border-t border-indigo-200 text-sm" data-testid={`award-banner-${a.lot_id}`}>
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="flex items-center gap-2">
            <Trophy size={14} className="text-indigo-700" />
            <span>
              {overrideApproved ? "Awarded (override applied)" : "Awarded"} at{" "}
              <span className="font-mono font-bold">{ev.currency} {a.winning_amount.toFixed(2)}</span> · {a.total_bids} bids
            </span>
          </div>
          {ov && (
            <div className="mt-2 text-xs border-l-2 border-amber-400 pl-3">
              <div className="flex items-center gap-2 text-amber-800 font-semibold">
                <ShieldAlert size={12} /> Override {ov.decision}
                {ov.variance_amount != null && (
                  <span className="font-mono text-slate-700">
                    Δ {ev.currency} {ov.variance_amount.toFixed(2)} ({ov.variance_pct?.toFixed(1)}%)
                  </span>
                )}
              </div>
              <div className="text-slate-700 mt-0.5"><strong>Reason:</strong> {ov.reason}</div>
              <div className="text-slate-500 mt-0.5">Proposed by {ov.proposed_by_name}{ov.decided_by_name ? ` · Decided by ${ov.decided_by_name}` : ""}</div>
            </div>
          )}
        </div>
        {isBuyer && (
          <div className="flex gap-2">
            {!ov && (
              <button onClick={() => onProposeOverride(a)} data-testid={`propose-override-${a.lot_id}`}
                className="text-xs px-3 py-1.5 border border-amber-400 text-amber-800 hover:bg-amber-100 inline-flex items-center gap-1">
                <ShieldAlert size={12} /> Propose override
              </button>
            )}
            {ov && ov.decision === "pending" && ov.proposed_by !== currentUserId && (
              <>
                <button onClick={() => onDecideOverride(a, "approved")} data-testid={`approve-override-${a.lot_id}`}
                  className="text-xs px-3 py-1.5 border border-green-400 text-green-800 hover:bg-green-100 inline-flex items-center gap-1">
                  <CheckCircle2 size={12} /> Approve override
                </button>
                <button onClick={() => onDecideOverride(a, "rejected")} data-testid={`reject-override-${a.lot_id}`}
                  className="text-xs px-3 py-1.5 border border-rose-400 text-rose-800 hover:bg-rose-100 inline-flex items-center gap-1">
                  <XCircle size={12} /> Reject
                </button>
              </>
            )}
            {ov && ov.decision === "pending" && ov.proposed_by === currentUserId && (
              <span className="text-xs text-slate-500 italic">Awaiting independent approver</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default function LotPanel({
  ev, lot, lotIndex, lotBids, justUpdated, supplier, isBuyer, currentUserId,
  bidLot, bidAmt, bidLead, busy,
  onFocusLot, onAmtChange, onLeadChange, onSubmit,
  onProposeOverride, onDecideOverride,
}) {
  const myBid = supplier && lotBids?.leaderboard.find((e) => e.mine);
  const forward = ev.auction_type === "forward";
  return (
    <div className={`border border-slate-200 ${justUpdated ? "bid-pulse" : ""}`} data-testid={`lot-${lotIndex}`}>
      <div className="flex items-center justify-between px-5 py-3 border-b border-slate-200 bg-slate-50">
        <div>
          <div className="font-display font-semibold">{lot.name}</div>
          <div className="text-xs text-slate-600">{lot.quantity} {lot.uom} · Start {ev.currency} {lot.starting_price}</div>
        </div>
        <div className="text-right">
          <div className="text-[10px] uppercase tracking-widest text-slate-500">{forward ? "Highest bid" : "Current best"}</div>
          <div className={`font-mono text-2xl font-bold ${forward ? "text-green-700" : "text-blue-700"}`}>
            {lotBids?.current_best != null ? `${ev.currency} ${lotBids.current_best.toFixed(2)}` : "—"}
          </div>
        </div>
      </div>

      {supplier && ev.status === "live" && (
        <BidForm
          ev={ev} lot={lot} lotBids={lotBids} lotIndex={lotIndex} myBid={myBid}
          busy={busy} focused={bidLot === lot.id} bidAmt={bidAmt} bidLead={bidLead}
          onFocusLot={onFocusLot} onAmtChange={onAmtChange} onLeadChange={onLeadChange} onSubmit={onSubmit}
        />
      )}

      <Leaderboard ev={ev} lotBids={lotBids} lotIndex={lotIndex} />
      <AwardBanner ev={ev} lotId={lot.id} isBuyer={isBuyer} currentUserId={currentUserId}
        onProposeOverride={onProposeOverride} onDecideOverride={onDecideOverride} />
    </div>
  );
}
