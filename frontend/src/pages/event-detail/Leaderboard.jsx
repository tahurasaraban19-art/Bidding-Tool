import React from "react";

export default function Leaderboard({ ev, lotBids, lotIndex }) {
  const rows = lotBids?.leaderboard || [];
  return (
    <table className="w-full text-sm" data-testid={`leaderboard-${lotIndex}`}>
      <thead className="text-[11px] uppercase tracking-widest text-slate-500">
        <tr>
          <th className="text-left px-5 py-2.5 w-16">Rank</th>
          <th className="text-left px-5 py-2.5">Bidder</th>
          <th className="text-right px-5 py-2.5">Amount</th>
          <th className="text-right px-5 py-2.5 hidden md:table-cell">Lead time</th>
          <th className="text-right px-5 py-2.5 hidden md:table-cell">Submitted</th>
        </tr>
      </thead>
      <tbody>
        {rows.length === 0 && (
          <tr><td colSpan={5} className="px-5 py-6 text-center text-slate-500">No bids yet.</td></tr>
        )}
        {rows.map((b, i) => (
          <tr key={b.bid_id} className={`${i % 2 ? "bg-slate-50" : ""} ${b.mine ? "ring-2 ring-blue-100" : ""}`}>
            <td className="px-5 py-2.5 font-mono font-bold">{b.rank}</td>
            <td className="px-5 py-2.5">
              {b.supplier_label}
              {b.mine && <span className="ml-2 text-[10px] uppercase tracking-widest text-blue-700 font-bold">You</span>}
            </td>
            <td className="px-5 py-2.5 font-mono font-bold text-right">{ev.currency} {b.amount.toFixed(2)}</td>
            <td className="px-5 py-2.5 font-mono text-right hidden md:table-cell">
              {b.lead_time_days != null ? `${b.lead_time_days}d` : "—"}
            </td>
            <td className="px-5 py-2.5 font-mono text-right text-slate-500 hidden md:table-cell">
              {new Date(b.created_at).toLocaleTimeString()}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
