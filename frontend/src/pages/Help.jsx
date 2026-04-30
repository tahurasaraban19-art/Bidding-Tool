import React, { useState, useMemo } from "react";
import { Link } from "react-router-dom";
import {
  BookOpen, Rocket, Building2, Users, ShieldCheck, HelpCircle,
  Search, ChevronRight, CheckCircle2, AlertTriangle, ListChecks,
  Gavel, TrendingDown, Webhook, KeyRound, ShieldOff, FileText,
  Plus, BarChart3, ShieldAlert, CreditCard, Mail,
} from "lucide-react";
import { useAuth, isBuyer, isSupplier, isAdmin } from "@/contexts/AuthContext";

/* ----------------------------------------------------------------------- */
/*  Manual content as plain data so it can be searched & rendered uniformly */
/* ----------------------------------------------------------------------- */

const SECTIONS = [
  {
    id: "getting-started",
    title: "Getting started",
    icon: Rocket,
    audience: "all",
    blurb: "What this platform does and the 60-second tour.",
    body: [
      {
        h: "What is the Bidding Platform?",
        p: "A sourcing & procurement control platform for lean enterprise teams. It lets you run reverse and forward auctions, enforce governance automatically, and produce audit-ready documentation in minutes.",
      },
      {
        h: "Two account worlds",
        p: "Enterprise buyers create events and award business. Suppliers receive invitations, submit bids, and manage their company profile + documents. The two flows are intentionally different.",
      },
      {
        h: "Your sidebar",
        p: "Everything you can do is one click away on the left. Items appear or hide based on your role — buyers see Events / Savings / Analytics, suppliers see Company Profile, platform admins see Break-glass.",
      },
    ],
  },

  /* -------------------------- BUYERS / ENTERPRISE -------------------------- */
  {
    id: "buyer-create-event",
    title: "Create your first sourcing event",
    icon: Plus,
    audience: "buyer",
    blurb: "Run a reverse auction in 5 steps.",
    steps: [
      "Click **Events → New Event** in the sidebar.",
      "**Step 1 — Basics:** name your event, pick reverse (purchasing) or forward (selling), pick currency.",
      "**Step 2 — Lots:** add one or more lots. Each lot has a name, qty, unit of measure, and a starting price. The starting price is your *baseline* used to compute savings later.",
      "**Step 3 — Rules:** choose bid increment (fixed/percentage/none), tie-breaker, anti-snipe extension (recommended: enable, 60s trigger / 60s extension).",
      "**Step 4 — Suppliers:** invite from your approved supplier list. Their identities are masked during the live auction (S-XXXXXX) and revealed at award.",
      "**Step 5 — Review & save.** The event is created in **draft** state.",
    ],
    tips: [
      "Multi-attribute scoring (price + lead time + quality) is available — toggle *criteria_enabled* and assign weights that sum to 1.0.",
      "Reserve price is optional. If set, bids that don't beat the reserve will not auto-award.",
    ],
  },
  {
    id: "buyer-lifecycle",
    title: "Submit, approve & launch the event",
    icon: ListChecks,
    audience: "buyer",
    blurb: "Segregation of duties is enforced — you can't approve your own event.",
    steps: [
      "Open the event detail page (Events → click row).",
      "Click **Submit for approval**. State moves to *submitted*.",
      "A *different* buyer (Approver role or buyer_admin) clicks **Approve**. State moves to *approved*.",
      "Click **Launch** when ready. State moves to *live* and suppliers can bid.",
      "When the timer ends — or you click **Close** — state becomes *closed* and **Award** is enabled.",
    ],
    tips: [
      "Platform admins can bypass SoD if absolutely required — every bypass is recorded in the tamper-evident audit log.",
      "Anti-snipe extension automatically pushes the end time when a bid lands inside the trigger window.",
    ],
  },
  {
    id: "buyer-award",
    title: "Award lots & override governance",
    icon: Gavel,
    audience: "buyer",
    blurb: "Auto-award by lowest qualifying bid, with an audited override path.",
    steps: [
      "Once the event is closed, click **Award**. The system auto-picks the lowest qualifying bid per lot (or highest in forward mode).",
      "Need a different winner? An Award Committee member clicks **Propose override** and supplies a *reason* (≥10 chars). State of that lot's award becomes *override-proposed*.",
      "An *independent* Approver decides — Approve or Reject. SoD enforced: the proposer cannot be the decider.",
      "Once awarded, click **Award document** to print the official award order (browser print → PDF).",
    ],
    tips: [
      "The award document includes lot-level winner, baseline, and savings — CFO-grade.",
      "Override decisions feed the override-rate analytic on **Analytics**.",
    ],
  },
  {
    id: "buyer-savings",
    title: "Run the savings dashboard & quarterly report",
    icon: TrendingDown,
    audience: "buyer",
    blurb: "Baseline-vs-awarded delta with CFO-grade quarterly export.",
    steps: [
      "Click **Savings** in the sidebar.",
      "The KPI strip shows total baseline, total awarded amount, total savings, value-weighted savings %, and event count.",
      "Drill down by **quarter** chart and by **auction type**.",
      "Click **CSV export** for the savings ledger or **Print quarterly report** for the print-friendly CFO-grade view.",
    ],
    tips: [
      "Savings % is value-weighted (∑savings ÷ ∑baseline × 100) — not the average of percentages — so big-ticket events dominate the headline number.",
    ],
  },
  {
    id: "buyer-analytics",
    title: "Advanced analytics",
    icon: BarChart3,
    audience: "buyer",
    blurb: "Targets, supplier scorecards, override rate.",
    body: [
      { h: "Savings targets", p: "Per-quarter target tracker (default 10% of baseline). Quarter status is colored green ≥100%, amber ≥75%, red below." },
      { h: "Supplier scorecards", p: "Per-supplier invitations, wins, win-rate, and total amount won." },
      { h: "Override rate", p: "How often awards were overridden, broken down by approved/rejected." },
    ],
  },
  {
    id: "buyer-suppliers",
    title: "Qualify & invite suppliers",
    icon: Users,
    audience: "buyer",
    blurb: "Approve trustworthy suppliers before they can bid.",
    steps: [
      "Open **Suppliers** in the sidebar.",
      "New suppliers register themselves and arrive with status *pending*.",
      "Open a supplier profile, review their categories, service areas, description, and uploaded documents.",
      "Click **Approve** to qualify them (they can now be invited) or **Reject** with a reason.",
      "Approved suppliers appear in the invitation picker on the event wizard step 4.",
    ],
  },
  {
    id: "buyer-anti-gaming",
    title: "Trust & safety: collusion analytics",
    icon: ShieldAlert,
    audience: "buyer",
    blurb: "Surface suspicious bidding patterns automatically.",
    body: [
      { h: "What it shows", p: "Shared-IP clusters (multiple suppliers bidding from the same network), burst velocity (≥5 bids in 5s), tight winning spreads (≤0.5%), and a per-supplier risk score (0–100)." },
      { h: "How to read it", p: "Risk-level *high* (≥60) means at least two independent signals fired against this supplier. Investigate before next invitation." },
      { h: "Time window", p: "Switch between 7 / 30 / 90 day windows from the dropdown." },
    ],
  },
  {
    id: "buyer-webhooks",
    title: "Integrate with your ERP via webhooks",
    icon: Webhook,
    audience: "buyer",
    blurb: "Durable, signed delivery with retry and dead-letter.",
    steps: [
      "Go to **Webhooks** in the sidebar.",
      "Add a destination URL. Optionally restrict to specific actions (e.g. `event.awarded, bid.place`).",
      "Every event triggers a signed POST: header `X-BiddingPlatform-Signature: sha256=…` over the canonical body. Verify it on your side using the same `WEBHOOK_SECRET`.",
      "Failed deliveries retry on exponential backoff: 30s → 2m → 10m → 1h → 6h → dead-letter.",
      "Use the **Recent deliveries** table to inspect attempts; click **Retry** on a failed/dead row to re-queue.",
    ],
    tips: [
      "All four headers ship: `X-BiddingPlatform-Signature`, `X-BiddingPlatform-Action`, `X-BiddingPlatform-Delivery`, `X-BiddingPlatform-Attempt`.",
      "The KPI strip on the page shows live counts of pending / delivered / failed / dead.",
    ],
  },
  {
    id: "buyer-billing",
    title: "Billing & subscription",
    icon: CreditCard,
    audience: "buyer",
    blurb: "Stripe-powered subscription tiers.",
    steps: [
      "Go to **Pricing**, pick a plan, and click **Subscribe**.",
      "You're redirected to Stripe Checkout. Test cards: `4242 4242 4242 4242`, any future date, any CVC.",
      "On success you return to **/billing/success** which polls the session until paid.",
    ],
  },
  {
    id: "audit-log",
    title: "Audit log",
    icon: FileText,
    audience: "buyer",
    blurb: "Tamper-evident chain of every material action.",
    body: [
      { h: "What's recorded", p: "Login attempts, event lifecycle transitions, bids, override proposals/decisions, award decisions, MFA events, break-glass reveals, webhook retries." },
      { h: "Tamper-evidence", p: "Each entry stores `prev_hash` and `hash` (SHA-256 over the canonical entry + previous hash). Any single modification breaks the chain — making tampering detectable." },
      { h: "Export", p: "Click **Export CSV** at top right to download the entire log for your auditors." },
    ],
  },

  /* ------------------------------- SUPPLIERS ------------------------------- */
  {
    id: "supplier-onboarding",
    title: "Set up your supplier company",
    icon: Building2,
    audience: "supplier",
    blurb: "First-time onboarding for suppliers.",
    steps: [
      "Register at **/register** with role *supplier_admin* and your company name.",
      "Open **Company Profile** in the sidebar.",
      "Fill in your categories (e.g. *IT Hardware, Office Supplies*) and service areas (e.g. *US, EU*).",
      "Upload your trust documents — certificates, insurance, ISO/SOC reports — under **Documents**.",
      "Wait for a buyer to qualify you. You'll see your status flip from *pending* to *approved*.",
    ],
  },
  {
    id: "supplier-bidding",
    title: "Place bids on a live event",
    icon: Gavel,
    audience: "supplier",
    blurb: "How to compete on a reverse auction.",
    steps: [
      "Open **Events** in the sidebar — only events you've been invited to are visible.",
      "Click into an event with status *live* to enter the bidding screen.",
      "Each lot has a current best price, a min-decrement, and a remaining timer.",
      "Type your amount (must beat current best by at least the min-decrement) and click **Place bid**. Repeat as needed.",
      "Optional: enter your *lead time* (days) and *quality score* if the buyer enabled multi-attribute scoring.",
      "Other suppliers' identities are masked as `S-XXXXXX` — you compete blind during the live auction.",
    ],
    tips: [
      "If the auction has anti-snipe enabled, bidding inside the trigger window will *extend* the auction. Plan accordingly.",
      "If you exceed the velocity limit (≥8 bids in 10s), the API returns 429 — slow down.",
    ],
  },
  {
    id: "supplier-documents",
    title: "Manage your supplier documents",
    icon: FileText,
    audience: "supplier",
    blurb: "Upload, replace, or remove certificates and contracts.",
    steps: [
      "Go to **Company Profile**.",
      "Use the **Upload document** button. Max 8 MB per file. PDF, image, Word/Excel and plain text are accepted.",
      "Each document has a virus-scan status (pending → clean once scanning is enabled).",
      "Buyers and platform admins can fetch your documents read-only — other suppliers cannot.",
      "Delete a document any time from the documents list.",
    ],
  },

  /* ----------------------------- PLATFORM ADMINS ---------------------------- */
  {
    id: "admin-break-glass",
    title: "Break-glass identity reveal",
    icon: ShieldOff,
    audience: "admin",
    blurb: "Reveal masked supplier identities under audit.",
    steps: [
      "Open **Break-glass** in the sidebar (platform_admin only).",
      "Pick the event whose suppliers must be revealed.",
      "Provide a justification of at least 30 characters — case ID, fraud audit reference, etc.",
      "Click **Reveal supplier identities**. The buyer tenant's admins are emailed automatically.",
      "The reveal is permanently chained into the audit log under action `event.break_glass_reveal`.",
    ],
    tips: [
      "Use only when a documented investigation requires it. Every reveal is forever visible to the owning buyer.",
    ],
  },
  {
    id: "admin-email-log",
    title: "Email log (forensic)",
    icon: Mail,
    audience: "admin",
    blurb: "Inspect every transactional email sent.",
    body: [
      { h: "Endpoint", p: "GET /api/admin/email-log returns the last 200 sends with provider, ok flag, message_id, and any error." },
      { h: "Categories", p: "Includes mfa, break_glass, and any future template categories." },
    ],
  },

  /* --------------------------------- COMMON -------------------------------- */
  {
    id: "mfa",
    title: "Enable multi-factor authentication",
    icon: KeyRound,
    audience: "all",
    blurb: "6-digit email OTP, valid for 5 minutes.",
    steps: [
      "Go to **MFA** in the sidebar.",
      "Click **Send code**. A 6-digit OTP is generated.",
      "Check your inbox (or the developer console in dev mode) for the code.",
      "Type it back and click **Verify**. MFA is now enabled on your account.",
    ],
    tips: [
      "If `EMAIL_PROVIDER=resend` is configured the code is delivered by email; otherwise it's logged server-side and surfaced as `dev_code` in the response for testing.",
    ],
  },
  {
    id: "security",
    title: "Security model in plain English",
    icon: ShieldCheck,
    audience: "all",
    blurb: "What the platform does to protect you.",
    body: [
      { h: "Multi-tenant isolation", p: "Every buyer organisation is a tenant; data queries are filtered by tenant_id at the database level." },
      { h: "Segregation of duties", p: "You cannot approve your own event. You cannot decide your own override. Platform admins can override SoD only with audit." },
      { h: "Tamper-evident audit", p: "Every action is hashed and chained — modifying any past entry breaks the chain." },
      { h: "Outbound webhook signing", p: "Every outbound webhook is HMAC-SHA256 signed with `WEBHOOK_SECRET`." },
      { h: "Identity masking", p: "During live bidding suppliers see only S-XXXXXX labels. Reveal happens at award; emergency reveal is platform_admin-only via break-glass." },
    ],
  },
];

/* -------------------------------------------------------------------- FAQ */
const FAQS = [
  {
    id: "faq-self-approve",
    q: "I created an event but I cannot approve it myself — why?",
    a: "Segregation of duties. The platform enforces that the *creator* and *approver* must be different humans. Ask another buyer in your tenant (with the buyer_admin or buyer_approver role) to approve it.",
  },
  {
    id: "faq-429",
    q: "My bid was rejected with HTTP 429 — what does that mean?",
    a: "Rate limited. The anti-gaming engine flagged ≥8 bids in 10 seconds from your supplier account. Wait a few seconds and try again.",
  },
  {
    id: "faq-savings-formula",
    q: "How is the savings % calculated?",
    a: "Value-weighted: (sum of savings across all lots) / (sum of baseline across all lots) × 100. This means a single big-ticket event dominates the headline number — exactly how a CFO would compute it.",
  },
  {
    id: "faq-masked-ids",
    q: "Why do I see masked supplier IDs like S-9F2A3B?",
    a: "Buyers see suppliers as masked labels during live bidding to remove bias and prevent collusion. Identities reveal on award.",
  },
  {
    id: "faq-mfa-not-arrived",
    q: "MFA email never arrived — what now?",
    a: "If the platform is configured with `EMAIL_PROVIDER=console` (default) emails are not actually sent — the code is logged server-side. Set `EMAIL_PROVIDER=resend` and provide a `RESEND_API_KEY` to enable delivery.",
  },
  {
    id: "faq-verify-signature",
    q: "How do I verify a webhook signature on my side?",
    a: "Take the raw request body, compute HMAC-SHA256 with your `WEBHOOK_SECRET`, hex-encode it, prefix with `sha256=`, and compare constant-time to the value in `X-BiddingPlatform-Signature`.",
  },
  {
    id: "faq-webhook-down",
    q: "What happens if my webhook endpoint is down?",
    a: "The platform retries with exponential backoff: 30s → 2m → 10m → 1h → 6h. After 6 attempts the row is dead-lettered and stays in the database for forensic inspection. You can manually retry from the Webhooks page.",
  },
  {
    id: "faq-export-audit",
    q: "Can I download my audit log?",
    a: "Yes — open Audit Log → Export CSV. Every line includes `prev_hash` and `hash` so external auditors can verify the chain.",
  },
];

/* ----------------------------------------------------------------- GLOSSARY */
const GLOSSARY = [
  { term: "Reverse auction", def: "Buyers post requirements, suppliers compete by lowering the price. The lowest qualifying bid wins." },
  { term: "Forward auction", def: "Sellers post inventory, buyers compete by raising the price. The highest qualifying bid wins." },
  { term: "Lot", def: "A single line item inside an event. An event can have many lots, each with its own winner." },
  { term: "Baseline", def: "The starting price you set for a lot — used as the reference to compute savings later." },
  { term: "Anti-snipe", def: "If a bid lands inside the trigger window (e.g. last 60s), the auction end is extended (e.g. by 60s) so other suppliers can react." },
  { term: "Override", def: "A formal change of the auto-picked winner. Requires a documented reason and a different person as approver (SoD)." },
  { term: "SoD", def: "Segregation of duties — preventing the same person from initiating *and* approving a sensitive action." },
  { term: "Audit chain", def: "Each audit entry stores a hash linking it to the previous entry; tampering breaks the chain." },
  { term: "Break-glass", def: "An emergency, fully-audited action that lifts the supplier identity mask. Platform admin only." },
  { term: "Dead-letter", def: "A webhook delivery that has failed all retry attempts. Kept for forensic inspection; can be manually retried." },
];

/* -------------------------------------------------------------- COMPONENTS */
function audienceLabel(a) {
  return { all: "All users", buyer: "Buyers", supplier: "Suppliers", admin: "Platform admins" }[a] || a;
}

function audienceBadge(a) {
  const map = {
    all: "bg-slate-100 text-slate-700 border-slate-300",
    buyer: "bg-blue-50 text-blue-700 border-blue-300",
    supplier: "bg-emerald-50 text-emerald-700 border-emerald-300",
    admin: "bg-rose-50 text-rose-700 border-rose-300",
  };
  return (
    <span className={`text-[10px] uppercase tracking-widest font-bold px-2 py-0.5 border ${map[a]}`}>
      {audienceLabel(a)}
    </span>
  );
}

function Markdownish({ text }) {
  // Lightweight bold rendering for **word**.
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return (
    <span>
      {parts.map((p, i) => {
        const stableKey = `${i}-${p.slice(0, 12)}`;
        return p.startsWith("**") && p.endsWith("**")
          ? <b key={stableKey}>{p.slice(2, -2)}</b>
          : <React.Fragment key={stableKey}>{p}</React.Fragment>;
      })}
    </span>
  );
}

function SectionCard({ section, defaultOpen }) {
  const [open, setOpen] = useState(!!defaultOpen);
  const Icon = section.icon;
  return (
    <div className="border border-slate-200 bg-white" data-testid={`help-section-${section.id}`} id={section.id}>
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center gap-4 px-6 py-4 hover:bg-slate-50 transition-colors text-left"
        data-testid={`help-toggle-${section.id}`}
      >
        <div className="w-10 h-10 bg-blue-50 text-blue-700 flex items-center justify-center shrink-0">
          <Icon size={18}/>
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <div className="font-display font-bold text-base">{section.title}</div>
            {audienceBadge(section.audience)}
          </div>
          <div className="text-sm text-slate-600 mt-0.5">{section.blurb}</div>
        </div>
        <ChevronRight size={18} className={`text-slate-400 transition-transform ${open ? "rotate-90" : ""}`}/>
      </button>

      {open && (
        <div className="px-6 pb-6 pt-1 border-t border-slate-100">
          {section.steps && (
            <ol className="space-y-3 mt-4">
              {section.steps.map((s, i) => (
                <li key={`${section.id}-step-${i}`} className="flex gap-3 text-sm">
                  <span className="shrink-0 w-6 h-6 bg-blue-700 text-white text-xs font-bold flex items-center justify-center rounded-full">{i + 1}</span>
                  <span className="leading-relaxed text-slate-700"><Markdownish text={s}/></span>
                </li>
              ))}
            </ol>
          )}
          {section.body && (
            <div className="space-y-4 mt-4">
              {section.body.map((b) => (
                <div key={`${section.id}-body-${b.h}`}>
                  <div className="font-semibold text-sm text-slate-900">{b.h}</div>
                  <div className="text-sm text-slate-700 mt-0.5 leading-relaxed">{b.p}</div>
                </div>
              ))}
            </div>
          )}
          {section.tips && section.tips.length > 0 && (
            <div className="mt-5 border-l-4 border-amber-400 bg-amber-50 px-4 py-3 space-y-2">
              {section.tips.map((t, i) => (
                <div key={`${section.id}-tip-${i}`} className="text-xs text-amber-900 flex gap-2">
                  <AlertTriangle size={12} className="mt-0.5 shrink-0"/> {t}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const TABS = [
  { id: "all",      label: "All",                icon: BookOpen },
  { id: "buyer",    label: "For buyers",         icon: Building2, requires: (u) => true },
  { id: "supplier", label: "For suppliers",      icon: Users },
  { id: "admin",    label: "For platform admin", icon: ShieldCheck },
  { id: "faq",      label: "FAQ",                icon: HelpCircle },
  { id: "glossary", label: "Glossary",           icon: BookOpen },
];

export default function Help() {
  const { user } = useAuth();
  const [tab, setTab] = useState("all");
  const [q, setQ] = useState("");

  // Pre-select the most useful tab for the role.
  const defaultTabRef = React.useRef(false);
  React.useEffect(() => {
    if (defaultTabRef.current || !user) return;
    defaultTabRef.current = true;
    if (isAdmin(user)) setTab("admin");
    else if (isBuyer(user)) setTab("buyer");
    else if (isSupplier(user)) setTab("supplier");
  }, [user]);

  const filteredSections = useMemo(() => {
    let out = SECTIONS;
    if (tab !== "all" && tab !== "faq" && tab !== "glossary") {
      out = out.filter(s => s.audience === tab || s.audience === "all");
    }
    if (q.trim()) {
      const needle = q.toLowerCase();
      out = out.filter(s => {
        if (s.title.toLowerCase().includes(needle)) return true;
        if (s.blurb.toLowerCase().includes(needle)) return true;
        const flat = [
          ...(s.steps || []),
          ...(s.tips || []),
          ...(s.body || []).flatMap(b => [b.h, b.p]),
        ].join(" ").toLowerCase();
        return flat.includes(needle);
      });
    }
    return out;
  }, [tab, q]);

  const filteredFaqs = useMemo(() => {
    if (!q.trim()) return FAQS;
    const needle = q.toLowerCase();
    return FAQS.filter(f => f.q.toLowerCase().includes(needle) || f.a.toLowerCase().includes(needle));
  }, [q]);

  const filteredGlossary = useMemo(() => {
    if (!q.trim()) return GLOSSARY;
    const needle = q.toLowerCase();
    return GLOSSARY.filter(g => g.term.toLowerCase().includes(needle) || g.def.toLowerCase().includes(needle));
  }, [q]);

  return (
    <div className="p-8 max-w-6xl" data-testid="help-page">
      <div className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold flex items-center gap-1">
        <BookOpen size={12}/> Help & Training
      </div>
      <h1 className="font-display text-3xl font-bold tracking-tight">User manual</h1>
      <p className="text-sm text-slate-600 mt-2 max-w-3xl">
        Step-by-step guides for every role on the platform. Use the tabs to scope the manual to your role,
        or search across all content. The platform is split into two account worlds — enterprise buyers and suppliers —
        with platform admins at the top for governance.
      </p>

      {/* Search */}
      <div className="mt-6 mb-6 relative">
        <Search size={16} className="absolute left-3 top-3 text-slate-400"/>
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search the manual… e.g. anti-snipe, savings, webhook signature"
          className="w-full border border-slate-300 pl-10 pr-3 py-2.5 text-sm focus:border-blue-700 focus:outline-none"
          data-testid="help-search"
        />
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 mb-8 border-b border-slate-200 pb-3">
        {TABS.map(t => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              data-testid={`help-tab-${t.id}`}
              className={`text-sm font-semibold px-4 py-2 inline-flex items-center gap-2 border ${
                active
                  ? "bg-blue-700 text-white border-blue-700"
                  : "border-slate-300 text-slate-700 hover:bg-slate-50"
              }`}
            >
              <Icon size={14}/> {t.label}
            </button>
          );
        })}
      </div>

      {/* Quick links */}
      {tab === "all" && !q && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-8" data-testid="help-quicklinks">
          <QuickLink to="#getting-started" icon={Rocket} title="Take the 60s tour" desc="What this platform is and how to find your way around."/>
          {(isBuyer(user) || isAdmin(user)) && (
            <>
              <QuickLink to="#buyer-create-event" icon={Plus} title="Create your first event" desc="A reverse auction in 5 steps."/>
              <QuickLink to="#buyer-savings" icon={TrendingDown} title="CFO-grade savings report" desc="Quarterly delta, value-weighted."/>
            </>
          )}
          {isSupplier(user) && (
            <>
              <QuickLink to="#supplier-onboarding" icon={Building2} title="Onboard your company" desc="Profile, categories, documents."/>
              <QuickLink to="#supplier-bidding" icon={Gavel} title="Place your first bid" desc="Live reverse auction walkthrough."/>
            </>
          )}
          <QuickLink to="#mfa" icon={KeyRound} title="Enable MFA" desc="6-digit email OTP."/>
          <QuickLink to="#security" icon={ShieldCheck} title="Security model" desc="Tamper-evident audit, SoD, masking."/>
        </div>
      )}

      {/* Sections */}
      {(tab === "all" || ["buyer", "supplier", "admin"].includes(tab)) && (
        <div className="space-y-3">
          {filteredSections.length === 0 && (
            <div className="text-sm text-slate-500 border border-dashed border-slate-300 px-6 py-10 text-center" data-testid="help-empty">
              No sections match "{q}". Try a different keyword.
            </div>
          )}
          {filteredSections.map(s => (
            <SectionCard key={s.id} section={s} defaultOpen={!!q}/>
          ))}
        </div>
      )}

      {/* FAQ */}
      {tab === "faq" && (
        <div className="space-y-3" data-testid="help-faqs">
          {filteredFaqs.length === 0 && (
            <div className="text-sm text-slate-500 border border-dashed border-slate-300 px-6 py-10 text-center">
              No FAQs match "{q}".
            </div>
          )}
          {filteredFaqs.map((f) => (
            <details key={f.id} className="border border-slate-200 bg-white p-5 group" data-testid={`help-faq-${f.id}`}>
              <summary className="cursor-pointer font-semibold text-sm flex items-center gap-2">
                <HelpCircle size={14} className="text-blue-700"/> {f.q}
              </summary>
              <p className="text-sm text-slate-700 mt-3 leading-relaxed">{f.a}</p>
            </details>
          ))}
        </div>
      )}

      {/* Glossary */}
      {tab === "glossary" && (
        <div className="border border-slate-200 bg-white" data-testid="help-glossary">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-[11px] uppercase tracking-widest text-slate-500">
              <tr><th className="text-left px-5 py-3 w-48">Term</th><th className="text-left px-5 py-3">Definition</th></tr>
            </thead>
            <tbody>
              {filteredGlossary.length === 0 && (
                <tr><td colSpan={2} className="px-5 py-8 text-center text-slate-500">No terms match "{q}".</td></tr>
              )}
              {filteredGlossary.map(g => (
                <tr key={g.term} className="border-t border-slate-100">
                  <td className="px-5 py-3 font-semibold">{g.term}</td>
                  <td className="px-5 py-3 text-slate-700">{g.def}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Footer */}
      <div className="mt-12 pt-6 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3 text-sm text-slate-500">
        <div className="flex items-center gap-2">
          <CheckCircle2 size={14} className="text-emerald-600"/>
          Manual built directly into the platform. Updated 2026-04-30.
        </div>
        <div className="flex gap-3">
          <Link to="/dashboard" className="text-blue-700 hover:underline" data-testid="help-back-dashboard">Back to dashboard</Link>
          <Link to="/audit" className="text-blue-700 hover:underline" data-testid="help-go-audit">Open audit log</Link>
        </div>
      </div>
    </div>
  );
}

function QuickLink({ to, icon: Icon, title, desc }) {
  return (
    <a href={to} className="border border-slate-200 bg-white p-4 hover:border-blue-400 hover:shadow-sm transition-all group" data-testid={`help-quicklink-${title.replace(/\s+/g, "-").toLowerCase()}`}>
      <div className="flex items-center gap-2 mb-1.5">
        <div className="w-7 h-7 bg-blue-50 text-blue-700 flex items-center justify-center group-hover:bg-blue-700 group-hover:text-white transition-colors">
          <Icon size={14}/>
        </div>
        <div className="font-semibold text-sm">{title}</div>
      </div>
      <div className="text-xs text-slate-600 leading-relaxed">{desc}</div>
    </a>
  );
}
