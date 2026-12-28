import { useEffect, useState } from 'react';

/** 今の時刻（intervalMs ごとに更新）。「○分前」などの表示に使う */
export function useNow(intervalMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}
