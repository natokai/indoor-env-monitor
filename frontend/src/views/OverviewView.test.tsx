import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { DailyCondition, DeviceImportLog, WeatherLatest, WeatherPlace, WeatherSource } from '../api/types';
import { MetricTile } from '../components/MetricTile';
import { METRICS } from '../lib/metrics';
import { COMFORT_RANGES, renderView, SNAPSHOT } from '../test/renderView';
import { OverviewView } from './OverviewView';

function render(source: WeatherSource, configured: boolean): string {
  const place: WeatherPlace = { source, name: '東京都千代田区', map_url: null, area_name: null, station_name: null };
  const weather: WeatherLatest = {
    current: {
      ts: '2026-11-03T03:00:00Z',
      source,
      temperature_c: 12.5,
      humidity_pct: 60,
      weather_code: source === 'jma' ? 100 : 0,
      fetched_at: '2026-11-03T03:00:00Z',
    },
    today: null,
  };
  return renderView(<OverviewView />, {
    weather,
    settings: { ...SNAPSHOT.settings, weather_place: configured ? place : null },
  });
}

describe('OverviewView の見出し', () => {
  beforeEach(() => {
    vi.useFakeTimers({ now: Date.parse('2026-11-05T00:30:00+09:00') });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('画面の名前の横に、同じ大きさで今日の日付を出す', () => {
    const html = render('jma', true);
    expect(html).toContain('<h1 id="page-title">概要（2026/11/05）</h1>');
    expect(html).not.toContain('曜日');
    expect(html).not.toContain('class="eyebrow"');
  });
});

describe('OverviewView のタイル', () => {
  it('温度・湿度・CO2 の順に並べる', () => {
    const labels = [...renderView(<OverviewView />).matchAll(/class="tile-head"><span>([^<]*)</g)];
    expect(labels.map((match) => match[1])).toEqual(['温度', '湿度', 'CO2']);
  });

  it('項目の名前は文字用の色、折れ線は線の色で描く', () => {
    const points = [0, 1].map((i) => ({ x: i, y: 20 + i }));
    const html = renderToStaticMarkup(
      <MetricTile
        metric={METRICS.temperature}
        bounds={{ min: 18, max: 28 }}
        value={21}
        stale={false}
        outdoorDifference={null}
        points={points}
        startMs={0}
        endMs={1}
        onOpen={() => undefined}
      />,
    );
    expect(html).toContain('--c:var(--temp-text)');
    expect(html).toContain('stroke:var(--temp)');
  });

  it('設定した基準値で、状態を決める', () => {
    const indoor = { ts: new Date().toISOString(), co2_ppm: 900, temperature_c: 22, humidity_pct: 50 };
    const status = (co2Max: number) => {
      const comfort_ranges = { ...COMFORT_RANGES, co2_max_ppm: co2Max };
      const html = renderView(<OverviewView />, { indoor, settings: { ...SNAPSHOT.settings, comfort_ranges } });
      return [...html.matchAll(/class="tile-status( is-warn)?">([^<]*)</g)].map((match) => match[2]);
    };
    expect(status(1000)).toEqual(['快適', '快適', '良好']);
    expect(status(800)).toEqual(['快適', '快適', '基準超え・換気をおすすめします']);
  });
});

describe('OverviewView の記録の時刻', () => {
  const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();
  const fresh = (minutes: number, lastImport: DeviceImportLog | null, importInterval = 10) => {
    const indoor = { ts: ago(minutes), co2_ppm: 600, temperature_c: 22, humidity_pct: 50 };
    return renderView(<OverviewView />, {
      indoor,
      lastImport,
      settings: { ...SNAPSHOT.settings, import_interval_min: importInterval },
    });
  };
  const ok: DeviceImportLog = { ts: ago(1), result: 'ok', records_lost: false };

  it('手で取り込む操作は出さない', () => {
    for (const minutes of [2, 90]) {
      const html = fresh(minutes, ok);
      expect(html).toContain('の記録（');
      expect(html).not.toMatch(/<button[^>]*>[^<]*取り込/);
    }
  });

  it('端末につながらなければ、確かめることを出す', () => {
    const notice = '端末につながりませんでした。端末の電源と Wi-Fi を確認してください';
    expect(fresh(2, ok)).not.toContain(notice);
    expect(fresh(2, { ...ok, result: 'failed' })).toContain(notice);
    expect(renderView(<OverviewView />, { lastImport: { ...ok, result: 'failed' } })).toContain(notice);
  });

  it('端末の準備がまだなら、接続の失敗ではなく、準備の画面へ案内する', () => {
    const settings = { ...SNAPSHOT.settings, device_paired: false };
    const html = renderView(<OverviewView />, { settings, lastImport: { ...ok, result: 'failed' } });
    expect(html).toContain('端末をまだ準備していません');
    expect(html).toContain('href="#device-setup"');
    expect(html).not.toContain('端末につながりませんでした');
  });

  it('取得間隔が60分のとき、次の取り込みを待つ間の記録を古いとみなさない', () => {
    expect(fresh(62, ok, 10)).toContain('fresh--stale');
    expect(fresh(62, ok, 60)).not.toContain('fresh--stale');
  });
});

describe('OverviewView の今日の体調', () => {
  const card = (todayCondition: DailyCondition | null) =>
    /<section class="card tile">.*?<\/section>/.exec(renderView(<OverviewView />, { todayCondition }))?.[0] ?? '';
  const today: DailyCondition = {
    date: '2026-11-05',
    condition: 'good',
    body_temp_c: 36.5,
    sleep_hours: 7,
    memo: null,
    updated_at: '2026-11-05T00:00:00Z',
  };

  it('右上の「体温・睡眠・メモを更新」を枠全体に広げ、記録の有無によらず体調を開けるようにする', () => {
    for (const condition of [today, null]) {
      expect(card(condition)).toMatch(
        /<h2 class="card-title">今日の体調<button type="button" class="tile-link sub">体温・睡眠・メモを更新<svg/,
      );
      expect(card(condition)).not.toContain('体温・睡眠・メモを直す');
    }
  });

  it('顔のボタンは、体調を開くボタンの中に入れない（押すだけで記録できるまま）', () => {
    const [, faces = ''] = card(today).split('</h2>');
    expect(faces.match(/<button[^>]*class="face"/g)).toHaveLength(3);
    expect(faces).toContain('data-level="good" aria-pressed="true"');
  });
});

describe('OverviewView の外の天気', () => {
  it('地域が未設定なら、前の値を出さずに設定を案内する', () => {
    const html = render('jma', false);
    expect(html).toMatch(/>設定で地域を選ぶ ›</);
    expect(html).not.toContain('12.5');
  });

  it('気象庁の値には、取得元の名前を添える', () => {
    const html = render('jma', true);
    expect(html).toContain('12.5');
    expect(html).toContain('<span class="sub">気象庁</span>');
  });

  // 値のそばにリンクを置くことが、Open-Meteo の利用条件（THIRD_PARTY_NOTICES.md）
  it('Open-Meteo の値には、取得元へのリンクを添える', () => {
    expect(render('open_meteo', true)).toMatch(/<span class="sub"><a href="https:\/\/open-meteo\.com\/"[^>]*>Open-Meteo<\/a><\/span>/);
  });
});
