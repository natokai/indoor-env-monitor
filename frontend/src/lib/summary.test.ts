import { describe, expect, it } from 'vitest';
import type { IndoorReading } from '../api/types';
import { COMFORT_RANGES } from '../test/renderView';
import { summarizeAir as summarize } from './summary';

// 2026-11-05 17:12 JST
const NOW = Date.UTC(2026, 10, 5, 8, 12);

const HOUR_MS = 60 * 60 * 1000;
const summarizeAir = (row: IndoorReading | null, now: number, staleAfterMs = HOUR_MS) =>
  summarize(row, now, COMFORT_RANGES, staleAfterMs);

function reading(
  ts: string,
  co2: number | null,
  temperature: number | null = 22,
  humidity: number | null = 50,
): IndoorReading {
  return { ts, co2_ppm: co2, temperature_c: temperature, humidity_pct: humidity };
}

describe('summarizeAir', () => {
  it('says there is no record yet', () => {
    expect(summarizeAir(null, NOW).kind).toBe('none');
  });

  it('recommends ventilation above 1,000 ppm before checking temperature', () => {
    const summary = summarizeAir(reading('2026-11-05T17:10:00+09:00', 1200, 30), NOW);

    expect(summary).toMatchObject({ kind: 'co2', title: '換気をおすすめします', warn: true });
    expect(summary.body).toContain('1,200ppm');
    expect(summary.stale).toBe(false);
  });

  it('reports temperature, then humidity, out of range', () => {
    expect(summarizeAir(reading('2026-11-05T17:10:00+09:00', 600, 17.9), NOW).kind).toBe(
      'temperature',
    );
    expect(summarizeAir(reading('2026-11-05T17:10:00+09:00', 600, 22, 72), NOW).kind).toBe(
      'humidity',
    );
  });

  it('does not call everything comfortable when a value is missing', () => {
    const ts = '2026-11-05T17:10:00+09:00';

    expect(summarizeAir(reading(ts, null), NOW)).toMatchObject({
      kind: 'partial',
      body: 'CO2の値がありません。温度・湿度は快適な範囲です。',
      warn: true,
    });
    expect(summarizeAir(reading(ts, 600, null, null), NOW).body).toBe(
      '温度・湿度の値がありません。CO2は快適な範囲です。',
    );
    expect(summarizeAir(reading(ts, null, null, null), NOW).body).toBe(
      '温度・湿度・CO2の値がありません。',
    );
  });

  it('すべて快適なときも、温度・湿度・CO2 の順に書く', () => {
    expect(summarizeAir(reading('2026-11-05T17:10:00+09:00', 600), NOW).body).toBe(
      '温度・湿度・CO2はすべて快適な範囲です。',
    );
  });

  it('does not say CO2 is within the limit when it is missing', () => {
    const ts = '2026-11-05T17:10:00+09:00';

    for (const row of [reading(ts, null, 30), reading(ts, null, 22, 80)]) {
      const { body } = summarizeAir(row, NOW);
      expect(body).toContain('CO2 の値は記録されていません。');
      expect(body).not.toContain('基準内');
    }
    expect(summarizeAir(reading(ts, 600, 30), NOW).body).toContain('CO2 は基準内です。');
  });

  it('says the air is in good condition at exactly 1,000 ppm', () => {
    expect(summarizeAir(reading('2026-11-05T17:10:00+09:00', 1000), NOW).title).toBe(
      '良い状態です',
    );
  });

  it('mentions the time of an old record', () => {
    const today = summarizeAir(reading('2026-11-05T14:02:00+09:00', 600), NOW);
    const yesterday = summarizeAir(reading('2026-11-04T21:05:00+09:00', 600), NOW);

    expect(today.stale).toBe(true);
    expect(today.body.startsWith('14:02 の記録では、')).toBe(true);
    expect(yesterday.body.startsWith('11/4 21:05 の記録では、')).toBe(true);
  });

  it('treats a record exactly one hour old as fresh', () => {
    expect(summarizeAir(reading('2026-11-05T16:12:00+09:00', 600), NOW).stale).toBe(false);
  });

  it('判定も文も、設定した基準値に合わせる', () => {
    const strict = {
      co2_max_ppm: 800,
      temperature_min_c: 20.5,
      temperature_max_c: 24,
      humidity_min_pct: 45,
      humidity_max_pct: 55,
    };
    const ts = '2026-11-05T17:10:00+09:00';

    expect(summarize(reading(ts, 801), NOW, strict, HOUR_MS).body).toContain('基準の 800ppm を超えています');
    expect(summarize(reading(ts, 800, 25), NOW, strict, HOUR_MS).body).toContain('快適な範囲（20.5〜24℃）の外です');
    expect(summarize(reading(ts, 800, 22, 60), NOW, strict, HOUR_MS).body).toContain('快適な範囲（45〜55%）の外です');
    expect(summarize(reading(ts, 800, 24, 55), NOW, strict, HOUR_MS).kind).toBe('good');
  });
});
