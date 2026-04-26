import React, { useEffect, useState } from "react";
import { api, API } from "@/lib/api";
import { logger } from "@/lib/logger";
import { Search, FileSpreadsheet } from "lucide-react";

export default function Audit() {
  const [logs, setLogs] = useState([]);
  const [q, setQ] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/audit-logs");
        setLogs(data);
      } catch (err) {
        logger.error("[audit] load failed:", err);
      }
    })();
  }, []);

  const filtered = logs.filter(l =>
    !q || l.action.toLowerCase().includes(q.toLowerCase()) ||
    (l.actor_email||"").toLowerCase().includes(q.toLowerCase()) ||
    (l.entity_type||"").toLowerCase().includes(q.toLowerCase())
  );

  return (
    <div className="p-8 max-w-7xl" data-testid="audit-page">
      <div className="flex items-end justify-between mb-6">
        <div>
          <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Compliance</div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Audit log</h1>
        </div>
        <button data-testid="audit-export" onClick={()=>window.open(`${API}/audit-logs.csv`, "_blank")}
          className="border border-slate-300 px-4 py-2 text-sm flex items-center gap-2 hover:bg-slate-50">
          <FileSpreadsheet size={14}/> Export CSV
        </button>
      </div>

      <div className="border border-slate-200">
        <div className="flex items-center px-3 py-2 border-b border-slate-200 text-slate-500">
          <Search size={14}/>
          <input data-testid="audit-search" value={q} onChange={(e)=>setQ(e.target.value)} placeholder="Search by action, user, or entity"
            className="text-sm py-1.5 px-2 border-0 focus:outline-none flex-1"/>
          <div className="text-[11px] text-slate-500 font-mono">{filtered.length} entries</div>
        </div>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr>
              <th className="text-left px-5 py-3">Timestamp</th>
              <th className="text-left px-5 py-3">Actor</th>
              <th className="text-left px-5 py-3">Action</th>
              <th className="text-left px-5 py-3 hidden md:table-cell">Entity</th>
              <th className="text-left px-5 py-3 hidden lg:table-cell">Payload</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 && <tr><td colSpan={5} className="px-5 py-10 text-center text-slate-500">No audit entries.</td></tr>}
            {filtered.map((l,i)=>(
              <tr key={l.id} className={i%2 ? "bg-slate-50":""} data-testid={`audit-${i}`}>
                <td className="px-5 py-2 font-mono text-xs text-slate-600">{new Date(l.created_at).toLocaleString()}</td>
                <td className="px-5 py-2 text-xs">{l.actor_email}</td>
                <td className="px-5 py-2"><code className="text-xs bg-slate-100 px-2 py-0.5">{l.action}</code></td>
                <td className="px-5 py-2 text-xs text-slate-600 hidden md:table-cell">{l.entity_type} · <span className="font-mono">{l.entity_id?.slice(0,8)}</span></td>
                <td className="px-5 py-2 text-[11px] font-mono text-slate-500 hidden lg:table-cell max-w-md truncate">{JSON.stringify(l.payload)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
