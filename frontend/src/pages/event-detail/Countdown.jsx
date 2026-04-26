import React, { useEffect, useState } from "react";

const COUNTDOWN_TICK_MS = 1000;

export default function Countdown({ to, onExpire }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), COUNTDOWN_TICK_MS);
    return () => clearInterval(t);
  }, []);
  const ms = Math.max(0, new Date(to).getTime() - now);
  useEffect(() => { if (ms === 0 && onExpire) onExpire(); }, [ms, onExpire]);
  const s = Math.floor(ms / 1000);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return (
    <div className="font-mono text-3xl font-bold tracking-tight tabular-nums" data-testid="countdown">
      {String(h).padStart(2, "0")}:{String(m).padStart(2, "0")}:{String(sec).padStart(2, "0")}
    </div>
  );
}
