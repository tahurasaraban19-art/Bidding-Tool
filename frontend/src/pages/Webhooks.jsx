import React, { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { Webhook, Plus, Trash2 } from "lucide-react";

export default function Webhooks() {
  const [list, setList] = useState([]);
  const [url, setUrl] = useState("");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const load = async () => {
    try { const { data } = await api.get("/webhooks"); setList(data); }
    catch (e) { logger.error("[webhooks]", e); }
  };
  useEffect(() => { load(); }, []);

  const create = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      await api.post("/webhooks", {
        url,
        event_filter: filter ? filter.split(",").map(s => s.trim()).filter(Boolean) : null,
      });
      setUrl(""); setFilter(""); load();
    } catch (e2) { setErr(formatApiError(e2.response?.data?.detail) || e2.message); }
    finally { setBusy(false); }
  };

  const remove = async (id) => {
    try { await api.delete(`/webhooks/${id}`); load(); }
    catch (e) { setErr(formatApiError(e.response?.data?.detail) || e.message); }
  };

  return (
    <div className="p-8 max-w-5xl" data-testid="webhooks-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">Integrations</div>
      <h1 className="font-display text-3xl font-bold tracking-tight mb-6">Outbound webhooks</h1>
      <p className="text-sm text-slate-600 mb-6">Receive real-time events (bid placed, event awarded, override decided…) signed with HMAC-SHA256 in <code className="bg-slate-100 px-1">X-BiddingPlatform-Signature</code> header.</p>

      <form onSubmit={create} className="border border-slate-200 p-5 mb-6 grid grid-cols-1 md:grid-cols-3 gap-3">
        <input data-testid="wh-url" required value={url} onChange={(e)=>setUrl(e.target.value)}
          placeholder="https://your-erp.example.com/webhook"
          className="md:col-span-2 border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none"/>
        <input data-testid="wh-filter" value={filter} onChange={(e)=>setFilter(e.target.value)}
          placeholder="event.awarded, bid.place"
          className="border border-slate-300 px-3 py-2 text-sm focus:border-blue-700 focus:outline-none"/>
        <button data-testid="wh-create" disabled={busy} type="submit"
          className="md:col-span-3 bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold py-2 flex items-center justify-center gap-2 disabled:opacity-50">
          <Plus size={14}/> Create webhook
        </button>
      </form>
      {err && <div className="mb-3 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}

      <div className="border border-slate-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
            <tr><th className="text-left px-5 py-3">URL</th><th className="text-left px-5 py-3">Filter</th><th className="px-5 py-3"></th></tr>
          </thead>
          <tbody>
            {list.length === 0 && <tr><td colSpan={3} className="px-5 py-10 text-center text-slate-500">No webhooks yet.</td></tr>}
            {list.map(s => (
              <tr key={s.id} className="border-t border-slate-100">
                <td className="px-5 py-3 break-all"><Webhook size={12} className="inline text-slate-500 mr-1"/> {s.url}</td>
                <td className="px-5 py-3 text-xs text-slate-600">{(s.event_filter || ["all"]).join(", ")}</td>
                <td className="px-5 py-3 text-right">
                  <button onClick={()=>remove(s.id)} className="text-xs px-3 py-1 border border-rose-300 text-rose-700 hover:bg-rose-50 inline-flex items-center gap-1">
                    <Trash2 size={12}/> Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
