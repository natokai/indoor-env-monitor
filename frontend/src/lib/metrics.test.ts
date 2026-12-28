import { describe, expect, it } from 'vitest';
import { COMFORT_RANGES } from '../test/renderView';
import { boundsOf, describeOutOfRange, describeRange, METRIC_ORDER, METRICS, statusText } from './metrics';

const STRICT = {
  co2_max_ppm: 800,
  temperature_min_c: 20.5,
  temperature_max_c: 24,
  humidity_min_pct: 45,
  humidity_max_pct: 55,
};

describe('METRIC_ORDER', () => {
  it('どの画面でも、温度・湿度・CO2 の順に並べる', () => {
    expect(METRIC_ORDER.map((key) => METRICS[key].label)).toEqual(['温度', '湿度', 'CO2']);
  });
});

describe('boundsOf', () => {
  it('設定した基準値から、項目ごとの範囲を取り出す', () => {
    expect(boundsOf(METRICS.co2, STRICT)).toEqual({ min: null, max: 800 });
    expect(boundsOf(METRICS.temperature, STRICT)).toEqual({ min: 20.5, max: 24 });
    expect(boundsOf(METRICS.humidity, STRICT)).toEqual({ min: 45, max: 55 });
  });
});

describe('基準値の説明', () => {
  it('範囲と、範囲の外を表す', () => {
    const texts = [METRICS.co2, METRICS.temperature, METRICS.humidity].map((metric) => {
      const bounds = boundsOf(metric, COMFORT_RANGES);
      return [describeRange(metric, bounds), describeOutOfRange(metric, bounds)];
    });
    expect(texts).toEqual([
      ['1,000ppm 以下', '1,000ppm 超え'],
      ['18〜28℃', '18〜28℃ の外'],
      ['40〜70%', '40〜70% の外'],
    ]);
  });

  it('小数の基準値は、そのまま出す', () => {
    expect(describeRange(METRICS.temperature, boundsOf(METRICS.temperature, STRICT))).toBe('20.5〜24℃');
  });
});

describe('statusText', () => {
  it('値と基準値から、状態の一言を決める', () => {
    const status = (key: keyof typeof METRICS, value: number | null, ranges = COMFORT_RANGES) =>
      statusText(METRICS[key], value, boundsOf(METRICS[key], ranges));
    expect([status('co2', 1000), status('co2', 1001)]).toEqual(['良好', '基準超え・換気をおすすめします']);
    expect([17.9, 18, 28.1].map((value) => status('temperature', value))).toEqual([
      '寒い・基準外',
      '快適',
      '暑い・基準外',
    ]);
    expect([39, 40, 71].map((value) => status('humidity', value))).toEqual(['乾燥・基準外', '快適', '多湿・基準外']);
    expect(status('co2', 900, STRICT)).toBe('基準超え・換気をおすすめします');
    expect(status('co2', null)).toBe('—');
  });
});
