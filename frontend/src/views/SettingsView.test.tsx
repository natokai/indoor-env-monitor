import { describe, expect, it } from 'vitest';
import type { WeatherPlace } from '../api/types';
import { COMFORT_RANGES, renderView, SNAPSHOT } from '../test/renderView';
import { SettingsView } from './SettingsView';
import { ComfortRangesForm } from './settings/ComfortRangesSection';
import { CorrectionForm } from './settings/CorrectionSection';
import { ImportIntervalForm } from './settings/ImportIntervalSection';

const LINK = 'https://www.google.com/maps/@35.6812,139.7671,15z';
const JMA: WeatherPlace = {
  source: 'jma',
  name: '東京都千代田区',
  map_url: LINK,
  area_name: '東京都 東京地方',
  station_name: '東京',
};

function render(place: WeatherPlace | null): string {
  return renderView(<SettingsView />, { settings: { ...SNAPSHOT.settings, weather_place: place } });
}

/** 表の1行を、入力欄を [値] にした文字にする */
function rowTexts(html: string): string[] {
  return [...html.matchAll(/<tr><th scope="row">.*?<\/tr>/g)].map(([row]) =>
    row.replace(/<input[^>]*value="([^"]*)"[^>]*>/g, '[$1]').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim(),
  );
}

describe('SettingsView', () => {
  it('地域・基準値の設定・測定値の補正・取得間隔・端末・最近の取得ログの順に並べる', () => {
    const html = render(JMA);
    expect(html).toContain('<h1 id="page-title">設定</h1>');
    expect([...html.matchAll(/<h2[^>]*>([^<]*)<\/h2>/g)].map((match) => match[1])).toEqual([
      '地域',
      '基準値の設定',
      '測定値の補正',
      'センサ情報の取得間隔',
      '端末',
      'センサ情報取得ログ',
    ]);
  });

  it('どの項目も、概要と同じ角の丸い枠で囲む', () => {
    const sections = render(JMA).match(/<section[^>]*>/g) ?? [];
    expect(sections).toHaveLength(6);
    for (const section of sections) expect(section).toContain('class="card setting"');
  });
});

describe('地域', () => {
  it('まだ設定していなければ、気象庁を選んだ状態で、未設定だと示す', () => {
    const html = render(null);
    expect(html).toContain('未設定');
    expect(html).toMatch(/<input[^>]*checked=""[^>]*value="jma"/);
  });

  it('場所の名前と、保存してあるリンクを出す', () => {
    const html = render(JMA);
    expect(html).toContain('東京都千代田区');
    expect(html).toContain('予報：東京都 東京地方 ／ 観測：東京');
    expect(html).toContain(`value="${LINK}"`);
  });

  it('緯度と経度に置き換えない', () => {
    const html = render({ ...JMA, source: 'open_meteo', area_name: null, station_name: null });
    expect(html).toContain('東京都千代田区');
    expect(html).toMatch(/<input[^>]*checked=""[^>]*value="open_meteo"/);
    expect(html).not.toMatch(/北緯|南緯|東経|西経/);
  });
});

describe('測定値の補正', () => {
  const correction = { co2_ppm: -30, temperature_c: -1.2, humidity_pct: 4 };
  const measured = { ts: '2026-11-03T03:00:00Z', co2_ppm: 842, temperature_c: 24.1, humidity_pct: 50.2 };

  it('端末の値・補正・補正後の値を並べる', () => {
    const html = renderView(<CorrectionForm correction={correction} measured={measured} />);
    expect(rowTexts(html)).toEqual(['温度 24.1℃ [-1.2]℃ 22.9℃', '湿度 50% [4]% 54%', 'CO2 842ppm [-30]ppm 812ppm']);
    expect(html).toContain('2026/11/03 12:00');
  });

  it('まだ記録がなくても、補正を入力できる', () => {
    const html = renderView(<CorrectionForm correction={correction} measured={null} />);
    expect(html).toContain('value="-1.2"');
    expect(html).toContain('—');
  });

  it('何も変えていなければ、どの項目も保存できない', () => {
    expect(render(JMA).match(/<button[^>]*disabled=""[^>]*>保存<\/button>/g)).toHaveLength(4);
  });
});

describe('基準値の設定', () => {
  it('下限と上限の入力欄に、保存してある値を入れる。CO2 は上限だけ', () => {
    const saved = { ...COMFORT_RANGES, co2_max_ppm: 800, temperature_min_c: 20.5 };
    const html = renderView(<ComfortRangesForm saved={saved} />);
    expect(rowTexts(html)).toEqual(['温度 [20.5]℃ [28]℃', '湿度 [40]% [70]%', 'CO2 — [800]ppm']);
    for (const label of ['CO2の上限', '温度の下限', '温度の上限', '湿度の下限', '湿度の上限']) {
      expect(html).toContain(`aria-label="${label}"`);
    }
  });
});

describe('センサ情報の取得間隔', () => {
  it('1分から60分までのプルダウンで、保存してある間隔を選んでおく', () => {
    const html = renderView(<ImportIntervalForm saved={15} />);
    const options = [...html.matchAll(/<option value="(\d+)"( selected="")?>(.*?)<\/option>/g)];
    expect(options).toHaveLength(60);
    expect([options[0]?.[3], options[59]?.[3]]).toEqual(['1分', '60分']);
    expect(options.filter((option) => option[2]).map((option) => option[1])).toEqual(['15']);
  });
});

describe('見本の設定', () => {
  it('通信が要る地域は変えられず、端末は本物の画面で準備する', () => {
    const html = renderView(<SettingsView />, { settings: { ...SNAPSHOT.settings, weather_place: JMA } }, { sample: true });
    expect(html).toContain('見本では、地域を変えられません');
    expect(html).toMatch(/<fieldset[^>]*disabled=""/);
    expect(html).toContain('href="/#device-setup"');
    expect(html).not.toContain('href="#device-setup"');
  });

  it('本物の設定からは、見本を開ける', () => {
    expect(render(JMA)).toContain('href="/sample/#overview"');
  });
});
