import React, { useEffect, useState, useCallback, useRef } from "react";
import { useParams, Link } from "react-router-dom";
import { api, formatApiError } from "@/lib/api";
import { useAuth, isBuyer, isSupplier } from "@/contexts/AuthContext";
import { ArrowLeft, Send, CheckCircle2, Play, Square, Trophy, Gavel, Clock, Users2, AlertCircle } from "lucide-react";

function Countdown({ to, onExpire }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const ms = Math.max(0, new Date(to).getTime() - now);
  useEffect(() => { if (ms === 0 && onExpire) onExpire(); }, [ms, onExpire]);
  const s = Math.floor(ms/1000), h = Math.floor(s/3600), m = Math.floor((s%3600)/60), sec = s%60;
  return (
    <div className="font-mono text-3xl font-bold tracking-tight tabular-nums" data-testid="countdown">
      {String(h).padStart(2,"0")}:{String(m).padStart(2,"0")}:{String(sec).padStart(2,"0")}
    </div>
  );
}

export default function EventDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const buyer = isBuyer(user);
  const supplier = isSupplier(user);
  const [ev, setEv] = useState(null);
  const [bids, setBids] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [bidLot, setBidLot] = useState(null);
  const [bidAmt, setBidAmt] = useState("");
  const [bidLead, setBidLead] = useState("");
  const prevBestRef = useRef({});
  const [pulse, setPulse] = useState({});

  const load = useCallback(async () => {
    try {
      const [e, b] = await Promise.all([api.get(`/events/${id}`), api.get(`/events/${id}/bids`)]);
      setEv(e.data);
      setBids(b.data);
      // pulse on changes
      const newPulse = {};
      b.data.lots.forEach(l => {
        const prev = prevBestRef.current[l.lot_id];
        if (prev !== undefined && prev !== l.current_best) newPulse[l.lot_id] = Date.now();
        prevBestRef.current[l.lot_id] = l.current_best;
      });
      if (Object.keys(newPulse).length) setPulse(p => ({ ...p, ...newPulse }));
    } catch (e2) { setErr(formatApiError(e2.response?.data?.detail) || e2.message); }
  }, [id]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!ev) return;
    if (ev.status === "live") {
      const t = setInterval(load, 2500);
      return () => clearInterval(t);
    }
  }, [ev?.status, load]);

  const transition = async (action) => {
    setBusy(true); setErr("");
    try { await api.post(`/events/${id}/${action}`); await load(); }
    catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
    finally { setBusy(false); }
  };

  const placeBid = async (lot_id) => {
    setErr(""); setBusy(true);
    try {
      const payload = { lot_id, amount: parseFloat(bidAmt), lead_time_days: bidLead? parseInt(bidLead): null };
      await api.post(`/events/${id}/bids`, payload);
      setBidAmt(""); setBidLead(""); setBidLot(null);
      await load();
    } catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
    finally { setBusy(false); }
  };

  if (!ev) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  const statusActions = () => {
    if (!buyer) return null;
    const a = [];
    if (ev.status==="draft") a.push({ k:"submit", label:"Submit for review", icon:Send, color:"bg-blue-700 hover:bg-blue-800" });
    if (ev.status==="submitted") a.push({ k:"approve", label:"Approve", icon:CheckCircle2, color:"bg-blue-700 hover:bg-blue-800" });
    if (ev.status==="approved") a.push({ k:"launch", label:"Launch event", icon:Play, color:"bg-green-700 hover:bg-green-800" });
    if (ev.status==="live") a.push({ k:"close", label:"Close event", icon:Square, color:"bg-rose-700 hover:bg-rose-800" });
    if (ev.status==="closed") a.push({ k:"award", label:"Award winners", icon:Trophy, color:"bg-indigo-700 hover:bg-indigo-800" });
    return a;
  };

  return (
    <div className="p-8 max-w-7xl" data-testid="event-detail-page">
      <Link to="/events" className="text-xs text-slate-500 hover:text-slate-900 flex items-center gap-1 mb-3">
        <ArrowLeft size={12}/> Back to events
      </Link>

      <div className="flex items-start justify-between gap-6 mb-6">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">{ev.auction_type} auction</div>
          <h1 className="font-display text-3xl font-bold tracking-tight" data-testid="event-title">{ev.title}</h1>
          {ev.description && <p className="text-sm text-slate-600 mt-1 max-w-2xl">{ev.description}</p>}
          <div className="flex items-center gap-3 mt-3">
            <span className={`chip chip-${ev.status}`} data-testid="event-status">{ev.status}</span>
            <span className="text-xs text-slate-500"><Users2 size={12} className="inline mr-1"/> {ev.invited_supplier_company_ids?.length} invited</span>
            <span className="text-xs text-slate-500"><Clock size={12} className="inline mr-1"/> {ev.duration_minutes}min</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {(statusActions()||[]).map(a=>(
            <button key={a.k} data-testid={`action-${a.k}`} disabled={busy} onClick={()=>transition(a.k)}
              className={`${a.color} text-white text-sm font-semibold px-4 py-2 flex items-center gap-2 disabled:opacity-60`}>
              <a.icon size={14}/> {a.label}
            </button>
          ))}
        </div>
      </div>

      {err && <div data-testid="event-error" className="mb-4 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2 flex items-center gap-2"><AlertCircle size={14}/> {err}</div>}

      {/* Live timer */}
      {ev.status==="live" && (
        <div className="border border-green-300 bg-green-50 p-5 mb-6 flex items-center justify-between" data-testid="live-banner">
          <div>
            <div className="text-[11px] uppercase tracking-widest text-green-800 font-semibold">Live · time remaining</div>
            <div className="text-green-900 mt-1"><Countdown to={ev.ends_at} onExpire={load}/></div>
          </div>
          <div className="text-right text-xs text-green-800">
            Ends at<br/><span className="font-mono">{new Date(ev.ends_at).toLocaleString()}</span>
          </div>
        </div>
      )}

      {/* Lots */}
      <div className="space-y-5">
        {ev.lots.map((lot, idx) => {
          const lotBids = bids?.lots.find(l=>l.lot_id===lot.id);
          const myBid = supplier && lotBids?.leaderboard.find(e=>e.mine);
          const justUpdated = pulse[lot.id] && (Date.now()-pulse[lot.id] < 1500);
          return (
            <div key={lot.id} className={`border border-slate-200 ${justUpdated? "bid-pulse":""}`} data-testid={`lot-${idx}`}>
              <div className="flex items-center justify-between px-5 py-3 border-b border-slate-200 bg-slate-50">
                <div>
                  <div className="font-display font-semibold">{lot.name}</div>
                  <div className="text-xs text-slate-600">{lot.quantity} {lot.uom} · Start {ev.currency} {lot.starting_price}</div>
                </div>
                <div className="text-right">
                  <div className="text-[10px] uppercase tracking-widest text-slate-500">Current best</div>
                  <div className="font-mono text-2xl font-bold text-blue-700">{lotBids?.current_best != null ? `${ev.currency} ${lotBids.current_best.toFixed(2)}` : "—"}</div>
                </div>
              </div>

              {/* Supplier bid input */}
              {supplier && ev.status==="live" && (
                <div className="p-4 bg-blue-50/50 border-b border-slate-200" data-testid={`bid-form-${idx}`}>
                  {myBid && <div className="text-xs text-slate-700 mb-2">Your current rank: <span className="font-mono font-bold">#{myBid.rank}</span> at <span className="font-mono">{ev.currency} {myBid.amount.toFixed(2)}</span></div>}
                  <div className="flex gap-2">
                    <input type="number" data-testid={`bid-amount-${idx}`} placeholder={`Your bid (≤ ${(lotBids?.current_best ?? lot.starting_price) - (ev.bid_increment_type==="percentage"? (lotBids?.current_best ?? lot.starting_price)*ev.bid_increment_value/100 : ev.bid_increment_value)})`}
                      value={bidLot===lot.id? bidAmt:""} onFocus={()=>setBidLot(lot.id)} onChange={(e)=>{setBidLot(lot.id); setBidAmt(e.target.value);}}
                      className="flex-1 border border-slate-300 px-3 py-2 text-sm font-mono focus:border-blue-700 focus:outline-none"/>
                    <input type="number" placeholder="Lead days" data-testid={`bid-lead-${idx}`}
                      value={bidLot===lot.id? bidLead:""} onChange={(e)=>{setBidLot(lot.id); setBidLead(e.target.value);}}
                      className="w-28 border border-slate-300 px-3 py-2 text-sm font-mono focus:border-blue-700 focus:outline-none"/>
                    <button data-testid={`submit-bid-${idx}`} onClick={()=>placeBid(lot.id)} disabled={busy || bidLot!==lot.id || !bidAmt}
                      className="bg-blue-700 hover:bg-blue-800 text-white font-semibold px-4 text-sm flex items-center gap-2 disabled:opacity-50">
                      <Gavel size={14}/> Submit bid
                    </button>
                  </div>
                </div>
              )}

              {/* Leaderboard */}
              <table className="w-full text-sm" data-testid={`leaderboard-${idx}`}>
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
                  {(lotBids?.leaderboard?.length || 0) === 0 && (
                    <tr><td colSpan={5} className="px-5 py-6 text-center text-slate-500">No bids yet.</td></tr>
                  )}
                  {lotBids?.leaderboard.map((b,i)=>(
                    <tr key={b.bid_id} className={`${i%2? "bg-slate-50":""} ${b.mine? "ring-2 ring-blue-100":""}`}>
                      <td className="px-5 py-2.5 font-mono font-bold">{b.rank}</td>
                      <td className="px-5 py-2.5">{b.supplier_label}{b.mine && <span className="ml-2 text-[10px] uppercase tracking-widest text-blue-700 font-bold">You</span>}</td>
                      <td className="px-5 py-2.5 font-mono font-bold text-right">{ev.currency} {b.amount.toFixed(2)}</td>
                      <td className="px-5 py-2.5 font-mono text-right hidden md:table-cell">{b.lead_time_days != null ? `${b.lead_time_days}d` : "—"}</td>
                      <td className="px-5 py-2.5 font-mono text-right text-slate-500 hidden md:table-cell">{new Date(b.created_at).toLocaleTimeString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {/* Award */}
              {ev.status==="awarded" && ev.award && (
                <div className="px-5 py-3 bg-indigo-50 border-t border-indigo-200 text-sm" data-testid={`award-${idx}`}>
                  {(()=>{
                    const a = ev.award.lots.find(x=>x.lot_id===lot.id);
                    if (!a || !a.winning_amount) return <span className="text-slate-600">No winner — no qualifying bids.</span>;
                    return <span><Trophy size={14} className="inline text-indigo-700 mr-1"/> Awarded at <span className="font-mono font-bold">{ev.currency} {a.winning_amount.toFixed(2)}</span> ({a.total_bids} bids).</span>;
                  })()}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
