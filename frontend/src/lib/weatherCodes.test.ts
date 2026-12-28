import { describe, expect, it } from 'vitest';
import { JMA_WEATHER_CODES } from './jmaWeatherCodes';
import { describeWeatherBasis, describeWeatherCode, weatherKind } from './weatherCodes';

describe('describeWeatherCode', () => {
  it('取得元ごとのコードの表で表示を決める', () => {
    expect(describeWeatherCode('jma', 101)).toBe('晴時々曇');
    expect(describeWeatherCode('jma', 313)).toBe('雨後曇');
    expect(describeWeatherCode('open_meteo', 2)).toBe('晴れ時々くもり');
    // 同じ数でも取得元で意味が違う
    expect(describeWeatherCode('jma', 3)).toBe('不明（3）');
    expect(describeWeatherCode('open_meteo', 3)).toBe('くもり');
  });

  it('コードがなければ —、表にないコードは不明', () => {
    expect(describeWeatherCode('jma', null)).toBe('—');
    expect(describeWeatherCode('open_meteo', undefined)).toBe('—');
    expect(describeWeatherCode('jma', 999)).toBe('不明（999）');
  });
});

describe('describeWeatherBasis', () => {
  const now = Date.parse('2026-11-05T19:15:00+09:00');

  it('気象庁の天気は、観測ではなく予報だと示す', () => {
    expect(describeWeatherBasis('jma', '2026-11-05T19:10:00+09:00', now)).toBe(
      '気温と湿度は 19:10 の観測、天気はその日の予報',
    );
  });

  it('Open-Meteo の値は、観測とは言わない', () => {
    expect(describeWeatherBasis('open_meteo', '2026-11-05T19:15:00+09:00', now)).toBe(
      '19:15 の値（予報モデルによる）',
    );
  });

  it('今日の値でなければ日付も出す', () => {
    expect(describeWeatherBasis('jma', '2026-11-04T19:10:00+09:00', now)).toContain('11/4 19:10 の観測');
  });
});

describe('weatherKind', () => {
  it.each([
    [100, 'clear'],
    [101, 'partly'],
    [211, 'partly'],
    [200, 'cloudy'],
    [209, 'fog'],
    [300, 'rain'],
    [102, 'rain'],
    [350, 'thunder'],
    [400, 'snow'],
    [450, 'snow'],
  ] as const)('気象庁の %i は %s', (code, kind) => {
    expect(weatherKind('jma', code)).toBe(kind);
  });

  it.each([
    [0, 'clear'],
    [2, 'partly'],
    [3, 'cloudy'],
    [45, 'fog'],
    [63, 'rain'],
    [73, 'snow'],
    [95, 'thunder'],
  ] as const)('WMO の %i は %s', (code, kind) => {
    expect(weatherKind('open_meteo', code)).toBe(kind);
  });

  it('コードがない・表にないときは cloudy', () => {
    expect(weatherKind('jma', null)).toBe('cloudy');
    expect(weatherKind('jma', 999)).toBe('cloudy');
  });

  it('気象庁の表のコードはすべて3桁で、表示がある', () => {
    for (const [code, [label]] of Object.entries(JMA_WEATHER_CODES)) {
      expect(code).toMatch(/^[1-4]\d\d$/);
      expect(label).not.toBe('');
    }
  });
});
