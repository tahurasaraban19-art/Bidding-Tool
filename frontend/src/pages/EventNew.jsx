import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";
import { ArrowLeft, ArrowRight, Plus, Trash2, CheckCircle2 } from "lucide-react";

function StepNumber({ index, currentStep }) {
  if (index < currentStep) {
    return (
      <span className="w-6 h-6 flex items-center justify-center border bg-blue-700 text-white border-blue-700">
        <CheckCircle2 size={12} />
      </span>
    );
  }
  if (index === currentStep) {
    return <span className="w-6 h-6 flex items-center justify-center border border-blue-700 text-blue-700">{index + 1}</span>;
  }
  return <span className="w-6 h-6 flex items-center justify-center border border-slate-300 text-slate-400">{index + 1}</span>;
}

const newLot = () => ({
  _key: (typeof crypto !== "undefined" && crypto.randomUUID) ? crypto.randomUUID() : `lot-${Date.now()}-${Math.random()}`,
  name: "", description: "", quantity: 1, uom: "unit", starting_price: 100, reserve_price: null,
});

const empty = {
  title: "",
  description: "",
  auction_type: "reverse",
  currency: "USD",
  bid_increment_type: "fixed",
  bid_increment_value: 10,
  tie_breaker: "earliest",
  duration_minutes: 60,
  extension_enabled: false,
  extension_trigger_seconds: 60,
  extension_seconds: 60,
  lots: [newLot()],
  invited_supplier_company_ids: [],
};

export default function EventNew() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [form, setForm] = useState(empty);
  const [suppliers, setSuppliers] = useState([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/suppliers");
        setSuppliers(data.filter(s => s.status === "approved"));
      } catch (err) {
        logger.error("[event-new] failed to load suppliers:", err);
      }
    })();
  }, []);

  const set = (k,v) => setForm(f => ({ ...f, [k]: v }));
  const setLot = (i, k, v) => setForm(f => {
    const lots = [...f.lots];
    lots[i] = { ...lots[i], [k]: v };
    return { ...f, lots };
  });
  const addLot = () => setForm(f => ({ ...f, lots: [...f.lots, { name:"", description:"", quantity:1, uom:"unit", starting_price:100, reserve_price:null }] }));
  const removeLot = (i) => setForm(f => ({ ...f, lots: f.lots.filter((_,j)=>j!==i) }));
  const toggleSupplier = (id) => setForm(f => ({
    ...f,
    invited_supplier_company_ids: f.invited_supplier_company_ids.includes(id)
      ? f.invited_supplier_company_ids.filter(x => x !== id)
      : [...f.invited_supplier_company_ids, id],
  }));

  const submit = async () => {
    setErr(""); setBusy(true);
    try {
      const payload = {
        ...form,
        lots: form.lots.map(({ _key, ...l }) => ({
          ...l,
          quantity: parseFloat(l.quantity) || 1,
          starting_price: parseFloat(l.starting_price) || 0,
          reserve_price: l.reserve_price !== null && l.reserve_price !== "" ? parseFloat(l.reserve_price) : null,
        })),
        bid_increment_value: parseFloat(form.bid_increment_value)||0,
        duration_minutes: parseInt(form.duration_minutes)||60,
      };
      const { data } = await api.post("/events", payload);
      navigate(`/events/${data.id}`);
    } catch (e) {
      setErr(formatApiError(e.response?.data?.detail) || e.message);
    } finally { setBusy(false); }
  };

  const steps = ["Basics","Lots","Rules","Suppliers","Review"];

  return (
    <div className="p-8 max-w-5xl" data-testid="event-wizard">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">New event</div>
      <h1 className="font-display text-3xl font-bold tracking-tight mb-6">Create reverse auction</h1>

      {/* Stepper */}
      <div className="flex items-center gap-2 mb-8">
        {steps.map((s,i)=>(
          <React.Fragment key={s}>
            <div className={`flex items-center gap-2 text-xs font-semibold uppercase tracking-widest ${i<=step? "text-blue-700":"text-slate-400"}`}>
              <StepNumber index={i} currentStep={step} />
              {s}
            </div>
            {i<steps.length-1 && <div className={`flex-1 h-px ${i<step? "bg-blue-700":"bg-slate-200"}`}/>}
          </React.Fragment>
        ))}
      </div>

      <div className="border border-slate-200 p-6 min-h-[360px]">
        {step===0 && (
          <div className="space-y-4" data-testid="step-basics">
            <Field label="Title" testId="event-title" value={form.title} onChange={(e)=>set("title", e.target.value)} required />
            <div>
              <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Description</label>
              <textarea data-testid="event-description" value={form.description} onChange={(e)=>set("description",e.target.value)} rows={4}
                className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none"/>
            </div>
            <div>
              <div className="text-xs uppercase tracking-wider text-slate-600 font-semibold mb-2">Auction type</div>
              <div className="grid grid-cols-2 gap-3">
                <button type="button" data-testid="type-reverse" onClick={()=>set("auction_type","reverse")}
                  className={`border p-4 text-left ${form.auction_type==="reverse"?"border-blue-700 bg-blue-50":"border-slate-300 hover:bg-slate-50"}`}>
                  <div className="font-semibold text-sm">Reverse · Procurement</div>
                  <div className="text-xs text-slate-600 mt-1">Lowest qualifying bid wins. Drives supplier prices down.</div>
                </button>
                <button type="button" data-testid="type-forward" onClick={()=>set("auction_type","forward")}
                  className={`border p-4 text-left ${form.auction_type==="forward"?"border-blue-700 bg-blue-50":"border-slate-300 hover:bg-slate-50"}`}>
                  <div className="font-semibold text-sm">Forward · Sales</div>
                  <div className="text-xs text-slate-600 mt-1">Highest bid wins. Drives buyer prices up.</div>
                </button>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <Field label="Currency" testId="event-currency" value={form.currency} onChange={(e)=>set("currency",e.target.value)} />
              <Field label="Duration (minutes)" testId="event-duration" type="number" min={5} value={form.duration_minutes} onChange={(e)=>set("duration_minutes",e.target.value)} />
            </div>
          </div>
        )}

        {step===1 && (
          <div className="space-y-4" data-testid="step-lots">
            {form.lots.map((l,i)=>(
              <div key={l._key} className="border border-slate-200 p-4">
                <div className="flex items-center justify-between mb-3">
                  <div className="text-xs uppercase tracking-widest font-semibold text-slate-500">Lot #{i+1}</div>
                  {form.lots.length>1 && (
                    <button data-testid={`remove-lot-${i}`} onClick={()=>removeLot(i)} className="text-rose-700 hover:bg-rose-50 p-1"><Trash2 size={14}/></button>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Name" testId={`lot-name-${i}`} value={l.name} onChange={(e)=>setLot(i,"name",e.target.value)} />
                  <Field label="UoM" testId={`lot-uom-${i}`} value={l.uom} onChange={(e)=>setLot(i,"uom",e.target.value)} />
                  <Field label="Quantity" testId={`lot-qty-${i}`} type="number" min={1} value={l.quantity} onChange={(e)=>setLot(i,"quantity",e.target.value)} />
                  <Field label="Starting price" testId={`lot-start-${i}`} type="number" min={0} value={l.starting_price} onChange={(e)=>setLot(i,"starting_price",e.target.value)} />
                  <Field label="Reserve (optional)" testId={`lot-reserve-${i}`} type="number" min={0} value={l.reserve_price ?? ""} onChange={(e)=>setLot(i,"reserve_price",e.target.value)} />
                  <Field label="Description" testId={`lot-desc-${i}`} value={l.description} onChange={(e)=>setLot(i,"description",e.target.value)} />
                </div>
              </div>
            ))}
            <button data-testid="add-lot" onClick={addLot} className="border border-slate-300 px-3 py-2 text-sm flex items-center gap-2 hover:bg-slate-50">
              <Plus size={14}/> Add lot
            </button>
          </div>
        )}

        {step===2 && (
          <div className="space-y-4" data-testid="step-rules">
            <div>
              <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Bid increment type</label>
              <select data-testid="rule-incr-type" value={form.bid_increment_type} onChange={(e)=>set("bid_increment_type",e.target.value)}
                className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none">
                <option value="fixed">Fixed amount</option>
                <option value="percentage">Percentage</option>
                <option value="none">None</option>
              </select>
            </div>
            <Field label={form.bid_increment_type==="percentage"? "Min decrement %":"Min decrement amount"}
              testId="rule-incr-val" type="number" min={0} value={form.bid_increment_value} onChange={(e)=>set("bid_increment_value",e.target.value)} />
            <div>
              <label className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Tie-breaker</label>
              <select data-testid="rule-tie" value={form.tie_breaker} onChange={(e)=>set("tie_breaker",e.target.value)}
                className="mt-1 w-full border border-slate-300 px-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none">
                <option value="earliest">Earliest bid wins</option>
                <option value="lead_time">Shorter lead time wins</option>
                <option value="none">No tie-breaker</option>
              </select>
            </div>
            <div className="border-t border-slate-200 pt-4 mt-4">
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" data-testid="rule-antisnipe" checked={form.extension_enabled}
                  onChange={(e)=>set("extension_enabled", e.target.checked)} className="accent-blue-700"/>
                <span className="text-xs uppercase tracking-wider text-slate-600 font-semibold">Anti-snipe extension</span>
              </label>
              <div className="text-xs text-slate-500 mt-1">Auto-extend the event when a bid arrives near closing time.</div>
              {form.extension_enabled && (
                <div className="grid grid-cols-2 gap-3 mt-3">
                  <Field label="Trigger window (seconds)" testId="rule-trigger-secs" type="number" min={5} value={form.extension_trigger_seconds} onChange={(e)=>set("extension_trigger_seconds", parseInt(e.target.value)||60)} />
                  <Field label="Extend by (seconds)" testId="rule-extend-secs" type="number" min={5} value={form.extension_seconds} onChange={(e)=>set("extension_seconds", parseInt(e.target.value)||60)} />
                </div>
              )}
            </div>
          </div>
        )}

        {step===3 && (
          <div data-testid="step-suppliers">
            <div className="text-xs uppercase tracking-wider text-slate-600 font-semibold mb-2">Invite suppliers</div>
            <div className="border border-slate-200 divide-y divide-slate-200 max-h-96 overflow-y-auto">
              {suppliers.length===0 && <div className="p-4 text-sm text-slate-500">No approved suppliers.</div>}
              {suppliers.map(s=>{
                const checked = form.invited_supplier_company_ids.includes(s.id);
                return (
                  <label key={s.id} className="flex items-start gap-3 p-3 hover:bg-slate-50 cursor-pointer">
                    <input type="checkbox" data-testid={`invite-${s.id}`} checked={checked} onChange={()=>toggleSupplier(s.id)}
                      className="mt-1 accent-blue-700"/>
                    <div className="flex-1">
                      <div className="font-semibold text-sm">{s.name}</div>
                      <div className="text-xs text-slate-600">{(s.categories||[]).join(", ")}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5">{(s.service_areas||[]).join(" · ")}</div>
                    </div>
                  </label>
                );
              })}
            </div>
            <div className="text-xs text-slate-500 mt-2">{form.invited_supplier_company_ids.length} selected</div>
          </div>
        )}

        {step===4 && (
          <div className="space-y-3 text-sm" data-testid="step-review">
            <Row k="Title" v={form.title}/>
            <Row k="Currency" v={form.currency}/>
            <Row k="Duration" v={`${form.duration_minutes} minutes`}/>
            <Row k="Increment" v={`${form.bid_increment_type} · ${form.bid_increment_value}`}/>
            <Row k="Tie-breaker" v={form.tie_breaker}/>
            <Row k="Lots" v={form.lots.map(l=>`${l.name} (${l.quantity} ${l.uom} @ ${l.starting_price})`).join(", ")}/>
            <Row k="Invited suppliers" v={`${form.invited_supplier_company_ids.length}`}/>
            {err && <div data-testid="wizard-error" className="text-sm text-rose-700 bg-rose-50 border border-rose-200 px-3 py-2">{err}</div>}
          </div>
        )}
      </div>

      <div className="flex justify-between mt-6">
        <button data-testid="wizard-back" onClick={()=>setStep(s=>Math.max(0,s-1))} disabled={step===0}
          className="border border-slate-300 px-4 py-2 text-sm flex items-center gap-2 hover:bg-slate-50 disabled:opacity-40">
          <ArrowLeft size={14}/> Back
        </button>
        {step<steps.length-1 ? (
          <button data-testid="wizard-next" onClick={()=>setStep(s=>s+1)}
            className="bg-blue-700 hover:bg-blue-800 text-white font-semibold px-4 py-2 text-sm flex items-center gap-2">
            Next <ArrowRight size={14}/>
          </button>
        ) : (
          <button data-testid="wizard-submit" onClick={submit} disabled={busy}
            className="bg-blue-700 hover:bg-blue-800 text-white font-semibold px-4 py-2 text-sm disabled:opacity-60">
            {busy? "Creating…":"Create draft event"}
          </button>
        )}
      </div>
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
function Row({k,v}) {
  return (
    <div className="grid grid-cols-3 gap-4 border-b border-slate-100 py-2">
      <div className="text-xs uppercase tracking-widest text-slate-500 font-semibold">{k}</div>
      <div className="col-span-2 break-words">{v || <span className="text-slate-400">—</span>}</div>
    </div>
  );
}
