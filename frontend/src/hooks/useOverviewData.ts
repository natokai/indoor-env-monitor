import { api } from '../api/client';
import type { IndoorReading } from '../api/types';
import { POLL_INTERVAL_MS } from '../config';
import { DAY_MS } from '../lib/datetime';
import { usePolling } from './usePolling';

/** 概要の小さな折れ線と、気づきの元データ（過去24時間の生データ） */
export interface OverviewData {
  startMs: number;
  endMs: number;
  day: IndoorReading[];
}

async function fetchOverviewData(signal: AbortSignal): Promise<OverviewData> {
  const endMs = Date.now();
  const startMs = endMs - DAY_MS;
  const day = await api.listIndoorReadings(
    { from: new Date(startMs).toISOString(), to: new Date(endMs).toISOString(), bucket: 'raw' },
    signal,
  );
  return { startMs, endMs, day };
}

export function useOverviewData(reloadToken: unknown) {
  return usePolling(fetchOverviewData, POLL_INTERVAL_MS, reloadToken);
}
