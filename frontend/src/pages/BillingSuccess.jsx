import React, { useEffect, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";
import { CheckCircle2, Loader2 } from "lucide-react";

const POLL_INTERVAL = 2000;
const MAX_ATTEMPTS = 8;

export default function BillingSuccess() {
  const [params] = useSearchParams();
  const sessionId = params.get("session_id");
  const [state, setState] = useState({ status: "checking", message: "Verifying payment…" });

  useEffect(() => {
    let attempts = 0;
    let t;
    const poll = async () => {
      attempts++;
      try {
        const { data } = await api.get(`/billing/checkout/status/${sessionId}`);
        if (data.payment_status === "paid") {
          setState({ status: "success", message: "Payment received — your plan is active." });
          return;
        }
        if (data.status === "expired") {
          setState({ status: "error", message: "Session expired. Please try again." });
          return;
        }
        if (attempts >= MAX_ATTEMPTS) {
          setState({ status: "error", message: "Timed out checking payment. Check email for confirmation." });
          return;
        }
        t = setTimeout(poll, POLL_INTERVAL);
      } catch (e) {
        logger.error("[billing] poll", e);
        setState({ status: "error", message: e.message });
      }
    };
    if (sessionId) poll();
    else setState({ status: "error", message: "Missing session_id" });
    return () => t && clearTimeout(t);
  }, [sessionId]);

  return (
    <div className="min-h-screen flex items-center justify-center p-8 bg-slate-50">
      <div className="bg-white border border-slate-200 p-8 max-w-md w-full" data-testid="billing-success">
        {state.status === "checking" && <Loader2 size={32} className="text-blue-700 animate-spin mb-3" />}
        {state.status === "success" && <CheckCircle2 size={32} className="text-green-700 mb-3" />}
        <h1 className="font-display text-2xl font-bold tracking-tight">{state.status === "success" ? "Subscription active" : (state.status === "error" ? "Payment issue" : "Processing")}</h1>
        <p className="text-sm text-slate-600 mt-2">{state.message}</p>
        <Link to="/dashboard" className="mt-6 inline-block bg-blue-700 hover:bg-blue-800 text-white font-semibold px-4 py-2 text-sm">Go to dashboard</Link>
      </div>
    </div>
  );
}
