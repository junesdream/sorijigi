"use client";

import { useEffect, useState } from "react";

// "12 s" since the step started; ticks once a second while it is shown.
export function ElapsedTimer({ startedAt }: { startedAt: number }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const tick = () => setSeconds(Math.max(0, Math.floor((Date.now() - startedAt) / 1000)));
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [startedAt]);
  return <span className="tabular-nums" data-testid="elapsed">{seconds} s</span>;
}
