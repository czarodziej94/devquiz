"use client";

import { useCallback, useEffect, useState } from "react";

/**
 * A countdown that follows the SERVER's clock, not the browser's.
 *
 * The API reports `seconds_left` (a duration measured by the server at response time). We turn
 * it into a deadline on a monotonic local clock, `performance.now()`, the moment the response
 * arrives. Two things follow from that:
 *  - changing the system clock or time zone cannot move the timer (a wall clock like
 *    `Date.now()` could be changed, and would also differ between server and device);
 *  - we recompute from the deadline on every tick instead of subtracting one per tick, so a
 *    throttled background tab cannot drift: when it wakes up, the next tick is correct.
 *
 * It is only a display. The server still decides whether an answer was in time.
 */
export function useServerCountdown() {
  const [deadline, setDeadline] = useState<number | null>(null);
  const [now, setNow] = useState(0);

  useEffect(() => {
    if (deadline === null) return;
    // The callback runs later, not during the effect, so this is not a cascading render.
    const id = setInterval(() => setNow(performance.now()), 250);
    return () => clearInterval(id);
  }, [deadline]);

  /** Start (or restart) from a server-reported duration; `null` stops the timer. */
  const start = useCallback((secondsLeft: number | null | undefined) => {
    if (secondsLeft === null || secondsLeft === undefined) {
      setDeadline(null);
      return;
    }
    const t = performance.now();
    setNow(t);
    setDeadline(t + secondsLeft * 1000);
  }, []);

  const remaining = deadline === null ? null : Math.max(0, (deadline - now) / 1000);
  return { remaining, start };
}
