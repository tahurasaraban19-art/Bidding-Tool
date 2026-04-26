import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";
import { useAuth, isBuyer } from "@/contexts/AuthContext";
import { Plus, Search } from "lucide-react";

export default function Events() {
  const { user } = useAuth();
  const [events, setEvents] = useState([]);
  const [filter, setFilter] = useState("all");
  const [q, setQ] = useState("");
  const buyer = isBuyer(user);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/events");
        setEvents(data);
      } catch (err) {
        logger.error("[events] load failed:", err);
      }
    })();
  }, []);

  const filtered = events.filter(e =>
    (filter === "all" || e.status === filter) &&
    (q === "" || e.title.toLowerCase().includes(q.toLowerCase()))
  );

  const tabs = ["all","draft","submitted","approved","live","closed","awarded"];

  return (
    <div className="p-8 max-w-7xl" data-testid="events-page">
      <div className="flex items-end justify-between mb-6">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Sourcing</div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Events</h1>
        </div>
        {buyer && (
          <Link to="/events/new" data-testid="btn-new-event"
            className="bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold px-4 py-2.5 flex items-center gap-2">
            <Plus size={14} /> New event
          </Link>
        )}
      </div>

      <div className="border border-slate-200">
        <div className="flex items-center justify-between border-b border-slate-200 px-2">
          <div className="flex overflow-x-auto">
            {tabs.map(t=>(
              <button key={t} data-testid={`filter-${t}`}
                onClick={()=>setFilter(t)}
                className={`px-4 py-3 text-xs uppercase tracking-widest font-semibold border-b-2 ${filter===t? "border-blue-700 text-blue-700":"border-transparent text-slate-500 hover:text-slate-900"}`}>
                {t}
              </button>
            ))}
          </div>
          <div className="px-3 flex items-center gap-2 text-slate-500">
            <Search size={14} />
            <input data-testid="search-events" value={q} onChange={(e)=>setQ(e.target.value)} placeholder="Search…"
              className="text-sm py-1.5 px-2 border-0 focus:outline-none w-40" />
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-500">No events found.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
              <tr>
                <th className="text-left px-5 py-3">Title</th>
                <th className="text-left px-5 py-3">Type</th>
                <th className="text-left px-5 py-3">Status</th>
                <th className="text-right px-5 py-3">Lots</th>
                <th className="text-right px-5 py-3 hidden md:table-cell">Currency</th>
                <th className="text-right px-5 py-3 hidden md:table-cell">Ends</th>
                <th className="px-5 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((e,i)=>(
                <tr key={e.id} className={i%2 ? "bg-slate-50" : ""}>
                  <td className="px-5 py-3 font-semibold">{e.title}</td>
                  <td className="px-5 py-3 text-slate-600">{e.auction_type}</td>
                  <td className="px-5 py-3"><span className={`chip chip-${e.status}`}>{e.status}</span></td>
                  <td className="px-5 py-3 text-right font-mono">{e.lots?.length || 0}</td>
                  <td className="px-5 py-3 text-right font-mono text-slate-600 hidden md:table-cell">{e.currency}</td>
                  <td className="px-5 py-3 text-right font-mono text-slate-600 hidden md:table-cell">{e.ends_at ? new Date(e.ends_at).toLocaleString(): "—"}</td>
                  <td className="px-5 py-3 text-right">
                    <Link to={`/events/${e.id}`} data-testid={`open-event-${e.id}`} className="text-xs text-blue-700 font-semibold hover:underline">Open</Link>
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
