import { useCallback, useEffect, useRef, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { logger } from "@/lib/logger";

export const REFRESH_INTERVAL_MS = 2500;
export const BID_PULSE_MS = 1500;

export default function useEventData(id) {
  const [ev, setEv] = useState(null);
  const [bids, setBids] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [pulse, setPulse] = useState({});
  const prevBestRef = useRef({});

  const load = useCallback(async () => {
    try {
      const [e, b] = await Promise.all([
        api.get(`/events/${id}`),
        api.get(`/events/${id}/bids`),
      ]);
      setEv(e.data);
      setBids(b.data);
      const newPulse = {};
      b.data.lots.forEach((l) => {
        const prev = prevBestRef.current[l.lot_id];
        if (prev !== undefined && prev !== l.current_best) newPulse[l.lot_id] = Date.now();
        prevBestRef.current[l.lot_id] = l.current_best;
      });
      if (Object.keys(newPulse).length) setPulse((p) => ({ ...p, ...newPulse }));
    } catch (apiErr) {
      logger.error("[event] load failed:", apiErr);
      setErr(formatApiError(apiErr.response?.data?.detail) || apiErr.message);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!ev || ev.status !== "live") return undefined;
    const t = setInterval(load, REFRESH_INTERVAL_MS);
    return () => clearInterval(t);
  }, [ev, load]);

  const transition = useCallback(async (action) => {
    setBusy(true); setErr("");
    try {
      await api.post(`/events/${id}/${action}`);
      await load();
    } catch (apiErr) {
      logger.error("[event] transition failed:", apiErr);
      setErr(formatApiError(apiErr.response?.data?.detail) || apiErr.message);
    } finally { setBusy(false); }
  }, [id, load]);

  const submitBid = useCallback(async (lot_id, amount, lead_time_days) => {
    setBusy(true); setErr("");
    try {
      await api.post(`/events/${id}/bids`, { lot_id, amount, lead_time_days });
      await load();
      return true;
    } catch (apiErr) {
      logger.error("[event] bid failed:", apiErr);
      setErr(formatApiError(apiErr.response?.data?.detail) || apiErr.message);
      return false;
    } finally { setBusy(false); }
  }, [id, load]);

  return { ev, bids, err, busy, pulse, load, transition, submitBid, setErr };
}
