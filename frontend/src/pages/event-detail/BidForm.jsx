import React from "react";
import { Gavel } from "lucide-react";

function calcStep(best, type, val) {
  if (type === "percentage") return (best * val) / 100;
  if (type === "fixed") return val;
  return 0;
}

export default function BidForm({
  ev, lot, lotBids, lotIndex, myBid, busy, focused,
  bidAmt, bidLead, onFocusLot, onAmtChange, onLeadChange, onSubmit,
}) {
  const forward = ev.auction_type === "forward";
  const best = lotBids?.current_best ?? lot.starting_price;
  const step = calcStep(best, ev.bid_increment_type, ev.bid_increment_value);
  const target = forward ? (best + step) : (best - step);
  const targetLabel = forward ? `≥ ${target.toFixed(2)}` : `≤ ${target.toFixed(2)}`;

  return (
    <div className="p-4 bg-blue-50/50 border-b border-slate-200" data-testid={`bid-form-${lotIndex}`}>
      {myBid && (
        <div className="text-xs text-slate-700 mb-2">
          Your current rank: <span className="font-mono font-bold">#{myBid.rank}</span>
          {" "}at <span className="font-mono">{ev.currency} {myBid.amount.toFixed(2)}</span>
        </div>
      )}
      <div className="flex gap-2">
        <input
          type="number"
          data-testid={`bid-amount-${lotIndex}`}
          placeholder={`Your bid (${targetLabel})`}
          value={focused ? bidAmt : ""}
          onFocus={() => onFocusLot(lot.id)}
          onChange={(e) => { onFocusLot(lot.id); onAmtChange(e.target.value); }}
          className="flex-1 border border-slate-300 px-3 py-2 text-sm font-mono focus:border-blue-700 focus:outline-none"
        />
        <input
          type="number"
          placeholder="Lead days"
          data-testid={`bid-lead-${lotIndex}`}
          value={focused ? bidLead : ""}
          onChange={(e) => { onFocusLot(lot.id); onLeadChange(e.target.value); }}
          className="w-28 border border-slate-300 px-3 py-2 text-sm font-mono focus:border-blue-700 focus:outline-none"
        />
        <button
          data-testid={`submit-bid-${lotIndex}`}
          onClick={() => onSubmit(lot.id)}
          disabled={busy || !focused || !bidAmt}
          className="bg-blue-700 hover:bg-blue-800 text-white font-semibold px-4 text-sm flex items-center gap-2 disabled:opacity-50"
        >
          <Gavel size={14} /> Submit bid
        </button>
      </div>
    </div>
  );
}
