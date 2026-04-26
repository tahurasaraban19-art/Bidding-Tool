import React from "react";
import { Trophy } from "lucide-react";
import BidForm from "./BidForm";
import Leaderboard from "./Leaderboard";

function AwardBanner({ ev, lotId }) {
  if (ev.status !== "awarded" || !ev.award) return null;
  const a = ev.award.lots.find((x) => x.lot_id === lotId);
  return (
    <div className="px-5 py-3 bg-indigo-50 border-t border-indigo-200 text-sm">
      {!a || !a.winning_amount ? (
        <span className="text-slate-600">No winner — no qualifying bids.</span>
      ) : (
        <span>
          <Trophy size={14} className="inline text-indigo-700 mr-1" />
          Awarded at <span className="font-mono font-bold">{ev.currency} {a.winning_amount.toFixed(2)}</span>
          {" "}({a.total_bids} bids).
        </span>
      )}
    </div>
  );
}

export default function LotPanel({
  ev, lot, lotIndex, lotBids, justUpdated, supplier,
  bidLot, bidAmt, bidLead, busy,
  onFocusLot, onAmtChange, onLeadChange, onSubmit,
}) {
  const myBid = supplier && lotBids?.leaderboard.find((e) => e.mine);
  return (
    <div className={`border border-slate-200 ${justUpdated ? "bid-pulse" : ""}`} data-testid={`lot-${lotIndex}`}>
      <div className="flex items-center justify-between px-5 py-3 border-b border-slate-200 bg-slate-50">
        <div>
          <div className="font-display font-semibold">{lot.name}</div>
          <div className="text-xs text-slate-600">{lot.quantity} {lot.uom} · Start {ev.currency} {lot.starting_price}</div>
        </div>
        <div className="text-right">
          <div className="text-[10px] uppercase tracking-widest text-slate-500">Current best</div>
          <div className="font-mono text-2xl font-bold text-blue-700">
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
      <AwardBanner ev={ev} lotId={lot.id} />
    </div>
  );
}
