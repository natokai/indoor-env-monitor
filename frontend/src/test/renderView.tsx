/** 画面のテストで共有する準備。ブラウザを使わず、最初に描かれる HTML だけを確かめる */
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AppContext, type AppState } from '../app/context';
import { ToastContext } from '../app/toast';
import type { ComfortRanges } from '../api/types';
import type { DashboardSnapshot } from '../hooks/useDashboardSnapshot';

/** 基準値の既定（DSN-0009） */
export const COMFORT_RANGES: ComfortRanges = {
  co2_max_ppm: 1000,
  temperature_min_c: 18,
  temperature_max_c: 28,
  humidity_min_pct: 40,
  humidity_max_pct: 70,
};

export const SNAPSHOT: DashboardSnapshot = {
  indoor: null,
  weather: { current: null, today: null },
  todayCondition: null,
  lastImport: null,
  settings: {
    comfort_ranges: COMFORT_RANGES,
    condition_auto_fill_since: null,
    device_paired: true,
    import_interval_min: 10,
    indoor_correction: { co2_ppm: 0, temperature_c: 0, humidity_pct: 0 },
    weather_place: null,
  },
};

const noop = () => undefined;

export function renderView(
  view: ReactNode,
  snapshot: Partial<DashboardSnapshot> = {},
  overrides: Partial<AppState> = {},
): string {
  const state: AppState = {
    sample: false,
    snapshot: { data: { ...SNAPSHOT, ...snapshot }, error: undefined },
    dataVersion: 0,
    reload: noop,
    navigate: noop,
    conditionDate: null,
    openCondition: noop,
    scheme: 'light',
    trendMetric: 'co2',
    setTrendMetric: noop,
    trendPeriod: '24h',
    setTrendPeriod: noop,
    ...overrides,
  };
  return renderToStaticMarkup(
    <ToastContext.Provider value={noop}>
      <AppContext.Provider value={state}>{view}</AppContext.Provider>
    </ToastContext.Provider>,
  );
}
