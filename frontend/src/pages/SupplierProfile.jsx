import React, { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { Save, Building2 } from "lucide-react";

export default function SupplierProfile() {
  const [me, setMe] = useState(null);
  const [form, setForm] = useState({ company_name: "", description: "", categories: "", service_areas: "" });
  const [err, setErr] = useState(""); const [ok, setOk] = useState(""); const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/suppliers/me");
        setMe(data);
        setForm({
          company_name: data.name || "",
          description: data.description || "",
          categories: (data.categories||[]).join(", "),
          service_areas: (data.service_areas||[]).join(", "),
        });
      } catch (err) {
        logger.error("[supplier-profile] load failed:", err);
      }
    })();
  }, []);

  const submit = async (e) => {
    e.preventDefault(); setErr(""); setOk(""); setBusy(true);
    try {
      const { data } = await api.patch("/suppliers/me", {
        company_name: form.company_name,
        description: form.description,
        categories: form.categories.split(",").map(s=>s.trim()).filter(Boolean),
        service_areas: form.service_areas.split(",").map(s=>s.trim()).filter(Boolean),
      });
      setMe(data); setOk("Profile updated.");
    } catch (e2) { setErr(formatApiError(e2.response?.data?.detail) || e2.message); }
    finally { setBusy(false); }
  };

  if (!me) return <div className="p-8 text-sm text-slate-500">Loading…</div>;

  return (
    <div className="p-8 max-w-3xl" data-testid="supplier-profile-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">My company</div>
      <h1 className="font-display text-3xl font-bold tracking-tight mb-2">Supplier profile</h1>
      <div className="flex items-center gap-3 mb-6">
        <div className="w-12 h-12 bg-slate-100 flex items-center justify-center"><Building2 size={20}/></div>
        <div>
          <div className="font-semibold">{me.name}</div>
          <span className={`chip chip-${me.status}`}>{me.status}</span>
        </div>
      </div>

      {ok && <div data-testid="profile-success" className="mb-3 text-sm text-green-800 bg-green-50 border border-green-200 px-3 py-2">{ok}</div>}
      {err && <div data-testid="profile-error" className="mb-3 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}

      <form onSubmit={submit} className="space-y-4 border border-slate-200 p-6">
        <Field label="Company name" testId="profile-name" value={form.company_name} onChange={(e)=>setForm({...form, company_name: e.target.value})} required />
        <div>
          <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Description</label>
          <textarea data-testid="profile-desc" rows={3} value={form.description} onChange={(e)=>setForm({...form, description: e.target.value})}
            className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none"/>
        </div>
        <Field label="Categories (comma-separated)" testId="profile-cats" value={form.categories} onChange={(e)=>setForm({...form, categories: e.target.value})} />
        <Field label="Service areas (comma-separated)" testId="profile-areas" value={form.service_areas} onChange={(e)=>setForm({...form, service_areas: e.target.value})} />
        <button data-testid="profile-save" type="submit" disabled={busy}
          className="bg-blue-700 hover:bg-blue-800 text-white font-semibold px-4 py-2 text-sm flex items-center gap-2 disabled:opacity-60">
          <Save size={14}/> Save changes
        </button>
      </form>
    </div>
  );
}

function Field({ label, testId, ...props }) {
  return (
    <div>
      <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">{label}</label>
      <input data-testid={testId} {...props}
        className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none"/>
    </div>
  );
}
