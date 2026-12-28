import { describe, expect, it } from 'vitest';
import type { IndoorReading } from '../api/types';
import { COMFORT_RANGES } from '../test/renderView';
import { METRICS } from './metrics';
import { buildWeekdayHourGrid, heatMidpoint, heatScaleOf, heatStep, toHourlySlots } from './weekdayHour';

const jst = (iso: string) => `${iso}+09:00`;

function reading(iso: string, co2: number | null, temperature: number | null = 22): IndoorReading {
  return { ts: jst(iso), co2_ppm: co2, temperature_c: temperature, humidity_pct: 50 };
}

describe('buildWeekdayHourGrid', () => {
  const slots = toHourlySlots([
    reading('2026-11-02T06:00:00', 1000, 18), // 月曜 6時
    reading('2026-11-09T06:00:00', 1200, 20), // 月曜 6時
    reading('2026-11-08T14:00:00', 700, 26), // 日曜 14時
    reading('2026-11-08T15:00:00', null, null), // 値なし
    reading('2026-11-20T06:00:00', 5000, 40), // 範囲外
  ]);
  const from = Date.parse(jst('2026-11-01T00:00:00'));
  const to = Date.parse(jst('2026-11-15T00:00:00'));

  it('averages one metric by weekday (Monday first) and hour', () => {
    const grid = buildWeekdayHourGrid(slots, METRICS.co2.indoor, from, to);

    expect(grid.cells[0]?.[6]).toBe(1100);
    expect(grid.cells[6]?.[14]).toBe(700);
    expect(grid.cells[6]?.[15]).toBeNull();
    expect(grid.cells[3]?.[6]).toBeNull();
    expect(grid.peakHour).toBe(6);
    expect(grid.lowHour).toBe(14);
  });

  it('works the same for temperature', () => {
    const grid = buildWeekdayHourGrid(slots, METRICS.temperature.indoor, from, to);

    expect(grid.cells[0]?.[6]).toBe(19);
    expect(grid.peakHour).toBe(14);
    expect(grid.lowHour).toBe(6);
  });

  it('has no peak without records', () => {
    expect(buildWeekdayHourGrid([], METRICS.co2.indoor, from, to)).toMatchObject({
      peakHour: null,
      lowHour: null,
    });
  });
});

describe('heatStep', () => {
  const scale = { low: 500, high: 1100 };

  it('splits low–high into 3 blue and 3 red steps around the midpoint', () => {
    expect(heatMidpoint(scale)).toBe(800);
    expect([500, 599, 600, 799, 800, 999, 1000].map((v) => heatStep(v, scale))).toEqual([
      0, 0, 1, 2, 3, 4, 5,
    ]);
  });

  it('clamps values outside the scale to the end steps', () => {
    expect(heatStep(300, scale)).toBe(0);
    expect(heatStep(1500, scale)).toBe(5);
  });

  it('uses the comfort ranges for temperature and humidity, and a fixed scale for CO2', () => {
    const ranges = { ...COMFORT_RANGES, co2_max_ppm: 800, temperature_min_c: 20.5 };
    expect(heatScaleOf(METRICS.temperature, ranges)).toEqual({ low: 20.5, high: 28 });
    expect(heatScaleOf(METRICS.humidity, ranges)).toEqual({ low: 40, high: 70 });
    expect(heatScaleOf(METRICS.co2, ranges)).toEqual({ low: 500, high: 1200 });
  });
});
