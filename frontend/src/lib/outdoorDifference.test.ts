import { describe, expect, it } from 'vitest';
import type { IndoorReading, OutdoorReading } from '../api/types';
import { METRICS } from './metrics';
import { currentDifference, MAX_TIME_APART_MS } from './outdoorDifference';

const INDOOR_AT = Date.UTC(2026, 10, 28, 12, 0);

function indoor(overrides: Partial<IndoorReading> = {}): IndoorReading {
  return {
    ts: new Date(INDOOR_AT).toISOString(),
    co2_ppm: 800,
    temperature_c: 22.5,
    humidity_pct: 48,
    ...overrides,
  };
}

function outdoor(offsetMs = 0, overrides: Partial<OutdoorReading> = {}): OutdoorReading {
  return {
    ts: new Date(INDOOR_AT + offsetMs).toISOString(),
    temperature_c: 10.2,
    humidity_pct: 70,
    ...overrides,
  };
}

describe('currentDifference', () => {
  it('subtracts the outdoor value from the indoor value', () => {
    expect(currentDifference(METRICS.temperature, indoor(), outdoor())).toBeCloseTo(12.3);
    expect(currentDifference(METRICS.humidity, indoor(), outdoor())).toBe(-22);
  });

  it('compares values up to an hour apart', () => {
    expect(currentDifference(METRICS.temperature, indoor(), outdoor(-MAX_TIME_APART_MS))).not.toBeNull();
    expect(currentDifference(METRICS.temperature, indoor(), outdoor(MAX_TIME_APART_MS + 1))).toBeNull();
  });

  it('has no difference without both values', () => {
    expect(currentDifference(METRICS.co2, indoor(), outdoor())).toBeNull();
    expect(currentDifference(METRICS.temperature, indoor({ temperature_c: null }), outdoor())).toBeNull();
    expect(currentDifference(METRICS.humidity, indoor(), outdoor(0, { humidity_pct: null }))).toBeNull();
    expect(currentDifference(METRICS.temperature, null, outdoor())).toBeNull();
    expect(currentDifference(METRICS.temperature, indoor(), null)).toBeNull();
  });
});
