import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";
import { useAuth, isBuyer, isSupplier } from "@/contexts/AuthContext";
import { ArrowRight, Activity, FileEdit, CheckCircle2, Trophy, Users2, Inbox, Radio, Gavel } from "lucide-react";

function Stat({ label, value, icon: Icon, accent, testId }) {
  return (
    <div className="border border-slate-200 p-5" data-testid={testId}>
      <div className="flex items-center justify-between">
        <div className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">{label}</div>
        {Icon && <Icon size={16} className={accent || "text-slate-400"} />}
      </div>
      <div className="mt-3 font-mono text-3xl font-bold tracking-tight">{value}</div>
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState(null);
  const [events, setEvents] = useState([]);
  const buyer = isBuyer(user);
  const supplier = isSupplier(user);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [s, e] = await Promise.all([api.get("/stats"), api.get("/events")]);
        if (cancelled) return;
        setStats(s.data);
        setEvents(e.data.slice(0, 6));
      } catch (err) {
        logger.error("[dashboard] failed to load:", err);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  return (
    <div className="p-8 max-w-7xl" data-testid="dashboard-page">
      <div className="flex items-end justify-between mb-8">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Overview</div>
          <h1 className="font-display text-3xl font-bold tracking-tight">
            Welcome back, {user?.name?.split(" ")[0]}.
          </h1>
          <p className="text-sm text-slate-600 mt-1">{user?.company_name} · <span className="uppercase tracking-wider text-blue-700 font-semibold">{user?.role?.replace("_"," ")}</span></p>
        </div>
        {buyer && (
          <Link to="/events/new" data-testid="cta-new-event"
            className="bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold px-4 py-2.5 transition-colors flex items-center gap-2">
            <Gavel size={14} /> Create new event
          </Link>
        )}
      </div>

      {/* Stats */}
      {buyer && stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-10">
          <Stat label="Total events" value={stats.total_events} icon={Activity} accent="text-blue-700" testId="stat-total" />
          <Stat label="Live now" value={stats.live} icon={Radio} accent="text-green-700" testId="stat-live" />
          <Stat label="Awarded" value={stats.awarded} icon={Trophy} accent="text-indigo-700" testId="stat-awarded" />
          <Stat label="Suppliers" value={stats.suppliers_count} icon={Users2} accent="text-slate-700" testId="stat-suppliers" />
        </div>
      )}
      {supplier && stats && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-10">
          <Stat label="Invitations" value={stats.invitations} icon={Inbox} accent="text-blue-700" testId="stat-invites" />
          <Stat label="Live now" value={stats.live_events} icon={Radio} accent="text-green-700" testId="stat-live" />
          <Stat label="My bids placed" value={stats.my_bids} icon={Gavel} accent="text-indigo-700" testId="stat-mybids" />
        </div>
      )}

      {/* Pipeline (buyer) */}
      {buyer && stats && (
        <div className="border border-slate-200 mb-10" data-testid="pipeline">
          <div className="px-5 py-3 border-b border-slate-200 text-[11px] uppercase tracking-widest font-semibold text-slate-600">Event pipeline</div>
          <div className="grid grid-cols-2 md:grid-cols-6 divide-x divide-slate-200">
            {[
              ["Draft","draft", FileEdit],
              ["Submitted","submitted", FileEdit],
              ["Approved","approved", CheckCircle2],
              ["Live","live", Radio],
              ["Closed","closed", CheckCircle2],
              ["Awarded","awarded", Trophy],
            ].map(([label,key,Icon])=>(
              <div key={key} className="p-4">
                <div className="flex items-center gap-2 text-[11px] uppercase tracking-widest text-slate-500"><Icon size={12}/> {label}</div>
                <div className="font-mono text-2xl font-bold mt-2">{stats[key] ?? 0}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Recent events */}
      <div className="border border-slate-200">
        <div className="flex items-center justify-between px-5 py-3 border-b border-slate-200">
          <div className="text-[11px] uppercase tracking-widest font-semibold text-slate-600">Recent events</div>
          <Link to="/events" data-testid="link-all-events" className="text-xs text-blue-700 font-semibold hover:underline flex items-center gap-1">
            View all <ArrowRight size={12} />
          </Link>
        </div>
        {events.length === 0 ? (
          <div className="p-8 text-sm text-slate-500 text-center">No events yet.</div>
        ) : (
          <table className="w-full text-sm" data-testid="recent-events-table">
            <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
              <tr>
                <th className="text-left px-5 py-3">Event</th>
                <th className="text-left px-5 py-3">Status</th>
                <th className="text-right px-5 py-3">Lots</th>
                <th className="text-right px-5 py-3 hidden sm:table-cell">Ends</th>
                <th className="px-5 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {events.map((e,i)=>(
                <tr key={e.id} className={i%2 ? "bg-slate-50" : ""}>
                  <td className="px-5 py-3 font-semibold">{e.title}</td>
                  <td className="px-5 py-3"><span className={`chip chip-${e.status}`}>{e.status}</span></td>
                  <td className="px-5 py-3 text-right font-mono">{e.lots?.length || 0}</td>
                  <td className="px-5 py-3 text-right font-mono text-slate-600 hidden sm:table-cell">
                    {e.ends_at ? new Date(e.ends_at).toLocaleString() : "—"}
                  </td>
                  <td className="px-5 py-3 text-right">
                    <Link to={`/events/${e.id}`} className="text-xs text-blue-700 font-semibold hover:underline">Open</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
