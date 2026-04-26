import React, { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { logger } from "@/lib/logger";
import { useAuth } from "@/contexts/AuthContext";

// REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
export default function AuthCallback() {
  const navigate = useNavigate();
  const { refetch } = useAuth();
  const processed = useRef(false);

  useEffect(() => {
    if (processed.current) return;
    processed.current = true;
    const hash = window.location.hash || "";
    const m = hash.match(/session_id=([^&]+)/);
    if (!m) { navigate("/login"); return; }
    const sessionId = decodeURIComponent(m[1]);
    (async () => {
      try {
        await api.post("/auth/google/session", { session_id: sessionId, role: "buyer_admin" });
        await refetch();
        navigate("/dashboard");
      } catch (e) {
        logger.error("[google-auth]", e);
        navigate("/login?err=google");
      }
    })();
  }, [navigate, refetch]);

  return (
    <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
      Signing you in…
    </div>
  );
}
