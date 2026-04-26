import React, { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { formatApiError } from "@/lib/api";
import { Gavel, Building2, Truck } from "lucide-react";

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [role, setRole] = useState("buyer_admin");
  const [form, setForm] = useState({
    name: "", email: "", password: "", company_name: "",
    categories: "", service_areas: "",
  });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const payload = {
        email: form.email.trim().toLowerCase(),
        password: form.password,
        name: form.name,
        role,
        company_name: form.company_name,
      };
      if (role === "supplier_admin") {
        payload.categories = form.categories.split(",").map((s) => s.trim()).filter(Boolean);
        payload.service_areas = form.service_areas.split(",").map((s) => s.trim()).filter(Boolean);
      }
      await register(payload);
      navigate("/dashboard");
    } catch (e2) {
      setErr(formatApiError(e2.response?.data?.detail) || e2.message);
    } finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-8 bg-slate-50">
      <div className="w-full max-w-2xl bg-white border border-slate-200 p-8" data-testid="register-form">
        <Link to="/login" className="flex items-center gap-2 mb-6">
          <div className="w-8 h-8 bg-blue-700 flex items-center justify-center"><Gavel size={16} className="text-white"/></div>
          <div className="font-display font-bold tracking-tight">BiddingPlatform</div>
        </Link>
        <h1 className="font-display text-3xl font-bold tracking-tight mb-1">Create account</h1>
        <p className="text-sm text-slate-600 mb-6">Choose your role to get started.</p>

        <div className="grid grid-cols-2 gap-3 mb-6">
          <button data-testid="role-buyer" type="button" onClick={() => setRole("buyer_admin")}
            className={`border p-4 text-left transition-colors ${role === "buyer_admin" ? "border-blue-700 bg-blue-50" : "border-slate-300 hover:bg-slate-50"}`}>
            <Building2 size={18} className="mb-2 text-blue-700" />
            <div className="font-semibold text-sm">Buyer organisation</div>
            <div className="text-xs text-slate-600">Run sourcing events and award contracts.</div>
          </button>
          <button data-testid="role-supplier" type="button" onClick={() => setRole("supplier_admin")}
            className={`border p-4 text-left transition-colors ${role === "supplier_admin" ? "border-blue-700 bg-blue-50" : "border-slate-300 hover:bg-slate-50"}`}>
            <Truck size={18} className="mb-2 text-blue-700" />
            <div className="font-semibold text-sm">Supplier company</div>
            <div className="text-xs text-slate-600">Bid on invitations and win contracts.</div>
          </button>
        </div>

        <form onSubmit={submit} className="grid grid-cols-2 gap-4">
          <Field label="Full name" testId="reg-name" value={form.name} onChange={set("name")} required />
          <Field label="Company name" testId="reg-company" value={form.company_name} onChange={set("company_name")} required />
          <Field label="Email" testId="reg-email" type="email" value={form.email} onChange={set("email")} required />
          <Field label="Password (min 6)" testId="reg-password" type="password" value={form.password} onChange={set("password")} required />
          {role === "supplier_admin" && (
            <>
              <Field label="Categories (comma-separated)" testId="reg-categories" value={form.categories} onChange={set("categories")} placeholder="IT Hardware, Office Supplies" full />
              <Field label="Service areas (comma-separated)" testId="reg-areas" value={form.service_areas} onChange={set("service_areas")} placeholder="US, EU, APAC" full />
            </>
          )}
          {err && <div data-testid="register-error" className="col-span-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}
          <button data-testid="register-submit" type="submit" disabled={busy}
            className="col-span-2 bg-blue-700 hover:bg-blue-800 disabled:opacity-60 text-white font-semibold py-2.5 text-sm">
            {busy ? "Creating…" : "Create account"}
          </button>
        </form>

        <div className="mt-6 text-sm text-slate-600">
          Already have an account? <Link to="/login" className="text-blue-700 font-semibold hover:underline">Sign in</Link>
        </div>
      </div>
    </div>
  );
}

function Field({ label, testId, full, ...props }) {
  return (
    <div className={full ? "col-span-2" : ""}>
      <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">{label}</label>
      <input data-testid={testId}
        {...props}
        className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none" />
    </div>
  );
}
