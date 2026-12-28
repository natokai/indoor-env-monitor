import { describe, expect, it } from 'vitest';
import type { DailyCondition, IndoorReading, OutdoorReading } from '../api/types';
import { buildMetricSeries } from './chartSeries';

const indoor: IndoorReading[] = [
  { ts: '2026-11-03T10:00:00+09:00', co2_ppm: 800, temperature_c: 22.1, humidity_pct: 45.0 },
  { ts: '2026-11-03T11:00:00+09:00', co2_ppm: 900, temperature_c: 22.4, humidity_pct: 46.0 },
  // 12時台は記録なし（端末の電源が切れていた）
  { ts: '2026-11-03T13:00:00+09:00', co2_ppm: 700, temperature_c: 21.9, humidity_pct: 44.0 },
];

const weather: OutdoorReading[] = [
  { ts: '2026-11-03T10:00:00+09:00', temperature_c: 15.0, humidity_pct: 60 },
];

const conditions: DailyCondition[] = [
  {
    date: '2026-11-03',
    condition: 'good',
    body_temp_c: 36.5,
    sleep_hours: 7,
    memo: null,
    updated_at: '2026-11-03T08:00:00+09:00',
  },
];

describe('buildMetricSeries', () => {
  it('breaks the indoor line where hourly data is missing', () => {
    const series = buildMetricSeries('co2', { period: '7d', indoor, weather, conditions });

    expect(series.indoor.map((p) => p.y)).toEqual([800, 900, null, 700]);
    expect(series.outdoor).toBeNull();
  });

  it('adds the outdoor line for temperature and humidity', () => {
    const source = { period: '24h' as const, indoor, weather, conditions };

    expect(buildMetricSeries('temperature', source).outdoor?.map((p) => p.y)).toEqual([15]);
    expect(buildMetricSeries('humidity', source).outdoor?.map((p) => p.y)).toEqual([60]);
  });

  it('places condition markers at noon (JST) only for 7d/30d', () => {
    const markers = (period: '24h' | '30d') =>
      buildMetricSeries('co2', { period, indoor, weather, conditions }).conditionMarkers;

    expect(markers('24h')).toEqual([]);
    expect(markers('30d')).toEqual([{ x: Date.UTC(2026, 10, 3, 3, 0), condition: 'good' }]);
  });
});
