import React, { useEffect, useState, useCallback } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { useAuth, isAdmin } from "@/contexts/AuthContext";
import { CheckCircle2, XCircle, Building2 } from "lucide-react";

export default function Suppliers() {
  const { user } = useAuth();
  const [list, setList] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/suppliers");
      setList(data);
    } catch (err) {
      logger.error("[suppliers] load failed:", err);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const setStatus = async (id, status) => {
    setBusy(true); setErr("");
    try { await api.post(`/suppliers/${id}/status`, { status }); await load(); }
    catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
    finally { setBusy(false); }
  };

  const canModerate = user && (user.role === "platform_admin" || user.role === "buyer_admin" || user.role === "buyer_approver");

  return (
    <div className="p-8 max-w-6xl" data-testid="suppliers-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Network</div>
      <h1 className="font-display text-3xl font-bold tracking-tight mb-6">Suppliers</h1>

      {err && <div className="mb-4 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}

      <div className="border border-slate-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr>
              <th className="text-left px-5 py-3">Company</th>
              <th className="text-left px-5 py-3 hidden md:table-cell">Categories</th>
              <th className="text-left px-5 py-3 hidden lg:table-cell">Service areas</th>
              <th className="text-left px-5 py-3">Status</th>
              {canModerate && <th className="px-5 py-3 text-right">Actions</th>}
            </tr>
          </thead>
          <tbody>
            {list.length===0 && <tr><td colSpan={5} className="px-5 py-10 text-center text-slate-500">No suppliers yet.</td></tr>}
            {list.map((s,i)=>(
              <tr key={s.id} className={i%2? "bg-slate-50":""} data-testid={`supplier-${i}`}>
                <td className="px-5 py-3">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 bg-slate-200 flex items-center justify-center"><Building2 size={16} className="text-slate-600"/></div>
                    <div>
                      <div className="font-semibold">{s.name}</div>
                      <div className="text-xs text-slate-500">{s.description || "—"}</div>
                    </div>
                  </div>
                </td>
                <td className="px-5 py-3 text-slate-600 hidden md:table-cell">{(s.categories||[]).join(", ") || "—"}</td>
                <td className="px-5 py-3 text-slate-600 hidden lg:table-cell">{(s.service_areas||[]).join(" · ") || "—"}</td>
                <td className="px-5 py-3"><span className={`chip chip-${s.status}`}>{s.status}</span></td>
                {canModerate && (
                  <td className="px-5 py-3 text-right whitespace-nowrap">
                    {s.status !== "approved" && (
                      <button data-testid={`approve-${s.id}`} disabled={busy} onClick={()=>setStatus(s.id,"approved")}
                        className="text-xs px-3 py-1.5 border border-green-300 text-green-700 hover:bg-green-50 mr-2 inline-flex items-center gap-1">
                        <CheckCircle2 size={12}/> Approve
                      </button>
                    )}
                    {s.status !== "rejected" && (
                      <button data-testid={`reject-${s.id}`} disabled={busy} onClick={()=>setStatus(s.id,"rejected")}
                        className="text-xs px-3 py-1.5 border border-rose-300 text-rose-700 hover:bg-rose-50 inline-flex items-center gap-1">
                        <XCircle size={12}/> Reject
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
