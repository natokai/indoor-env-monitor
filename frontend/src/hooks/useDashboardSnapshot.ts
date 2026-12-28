import { api } from '../api/client';
import type { DailyCondition, DeviceImportLog, DisplaySettings, IndoorReading, WeatherLatest } from '../api/types';
import { POLL_INTERVAL_MS } from '../config';
import { todayIsoDate } from '../lib/datetime';
import { usePolling } from './usePolling';

/** カードに出す最新の値一式 */
export interface DashboardSnapshot {
  indoor: IndoorReading | null;
  weather: WeatherLatest;
  todayCondition: DailyCondition | null;
  /** 最後の自動の取り込み（まだなければ null） */
  lastImport: DeviceImportLog | null;
  settings: DisplaySettings;
}

async function fetchDashboardSnapshot(signal: AbortSignal): Promise<DashboardSnapshot> {
  const today = todayIsoDate();
  const [indoor, weather, conditions, imports, settings] = await Promise.all([
    api.getLatestIndoorReading(signal),
    api.getLatestWeather(signal),
    api.listConditions({ from: today, to: today }, signal),
    api.listDeviceImports({ limit: 1 }, signal),
    api.getDisplaySettings(signal),
  ]);
  return {
    indoor,
    weather,
    todayCondition: conditions[0] ?? null,
    lastImport: imports[0] ?? null,
    settings,
  };
}

/** 最新値を60秒ごとに取り直す（DSN-0093）。reloadToken を変えるとすぐに取り直す */
export function useDashboardSnapshot(reloadToken: unknown) {
  return usePolling(fetchDashboardSnapshot, POLL_INTERVAL_MS, reloadToken);
}
