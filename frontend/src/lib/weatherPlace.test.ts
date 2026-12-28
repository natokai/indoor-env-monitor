import { describe, expect, it } from 'vitest';
import { ApiError } from '../api/client';
import type { WeatherPlace } from '../api/types';
import { describeForecastArea, describePlace, describePlaceError, toPlaceInput } from './weatherPlace';

const LINK = 'https://maps.app.goo.gl/AbC123';
const JMA: WeatherPlace = {
  source: 'jma',
  name: '東京都千代田区',
  map_url: LINK,
  area_name: '東京都 東京地方',
  station_name: '東京',
};
const OPEN_METEO: WeatherPlace = { ...JMA, source: 'open_meteo', area_name: null, station_name: null };

describe('describePlace', () => {
  it('場所の名前を出す', () => {
    expect(describePlace(JMA)).toBe('東京都千代田区');
  });

  it('名前が分からなければ、予報の区域の名前を出す', () => {
    expect(describePlace({ ...JMA, name: null })).toBe('東京都 東京地方');
  });

  it('どちらも分からなければ、することを伝える', () => {
    expect(describePlace({ ...OPEN_METEO, name: null, map_url: null })).toBe(
      '地名が未確認です。リンクを貼って保存してください',
    );
    expect(describePlace({ ...OPEN_METEO, name: null })).toBe('地名を確認できませんでした');
    expect(describePlace(null)).toBe('未設定');
  });
});

describe('describeForecastArea', () => {
  it('気象庁なら、予報の区域と観測の地点を伝える', () => {
    expect(describeForecastArea(JMA)).toBe('予報：東京都 東京地方 ／ 観測：東京');
    expect(describeForecastArea(OPEN_METEO)).toBeNull();
    expect(describeForecastArea(null)).toBeNull();
  });
});

describe('toPlaceInput', () => {
  it('何も変えていなければ、保存するものはない', () => {
    expect(toPlaceInput(JMA, 'jma', LINK)).toBeNull();
    expect(toPlaceInput(null, 'jma', '  ')).toBeNull();
  });

  it('リンクを消しただけでは、保存してあるリンクを変えない', () => {
    expect(toPlaceInput(JMA, 'jma', '')).toBeNull();
  });

  it('新しいリンクだけを送る', () => {
    expect(toPlaceInput(JMA, 'jma', ' https://maps.app.goo.gl/New ')).toEqual({
      source: 'jma',
      map_url: 'https://maps.app.goo.gl/New',
    });
    expect(toPlaceInput(null, 'jma', LINK)).toEqual({ source: 'jma', map_url: LINK });
  });

  it('取得元だけを変えるときは、リンクを送り直さない', () => {
    expect(toPlaceInput(JMA, 'open_meteo', LINK)).toEqual({ source: 'open_meteo', map_url: null });
  });

  it('名前を確認できていなければ、同じリンクでもう一度調べられる', () => {
    expect(toPlaceInput({ ...OPEN_METEO, name: null }, 'open_meteo', LINK)).toEqual({
      source: 'open_meteo',
      map_url: LINK,
    });
  });
});

describe('describePlaceError', () => {
  it.each([
    [400, 'link_required', 'Google マップのリンクを貼ってください'],
    [400, 'unsupported_link', 'Google マップのリンクではありません'],
    [400, 'no_coordinates', 'リンクから場所を読み取れません'],
    [400, 'outside_japan', '日本の市区町村の中を選んでください'],
    [502, 'unavailable', '天気を取得できない'],
  ])('%i %s は、直し方の分かる文にする', (status, detail, expected) => {
    expect(describePlaceError(new ApiError(status, detail))).toContain(expected);
  });

  it('ほかの失敗は、理由をそのまま添える', () => {
    expect(describePlaceError(new ApiError(503, 'Database is unavailable'))).toContain('Database is unavailable');
    expect(describePlaceError(new TypeError('Failed to fetch'))).toContain('Failed to fetch');
    // オブジェクトが元から持つ名前を、理由と取り違えない
    expect(describePlaceError(new ApiError(500, 'toString'))).toContain('toString');
  });
});
