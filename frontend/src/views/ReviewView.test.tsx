import { describe, expect, it } from 'vitest';
import type { DailyCondition, MetricSummary } from '../api/types';
import type { CalendarData } from '../hooks/useCalendarMonth';
import type { ReviewData } from '../hooks/useReviewData';
import { COMFORT_RANGES, renderView } from '../test/renderView';
import { IndoorStatsRow } from './review/IndoorStatsCard';
import { ReviewContent } from './ReviewView';

const NOW = Date.parse('2026-11-05T12:00:00+09:00');
const DAY = 24 * 60 * 60 * 1000;

const DATA: ReviewData = { heatmapFromMs: NOW - 28 * DAY, heatmapToMs: NOW, hourly: [] };

const CONDITION: DailyCondition = {
  date: '2026-11-04',
  condition: 'good',
  body_temp_c: null,
  sleep_hours: null,
  memo: null,
  updated_at: '2026-11-04T00:00:00Z',
};
const CALENDAR: CalendarData = { month: '2026-11', today: '2026-11-05', conditions: [CONDITION], daily: [] };

const noop = () => undefined;
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const renderReview = (calendar: CalendarData = CALENDAR) =>
  renderView(
    <ReviewContent
      data={DATA}
      calendar={calendar}
      ranges={COMFORT_RANGES}
      onMoveMonth={noop}
      onShowMonth={noop}
    />,
  );
/** aria-label で探したプルダウンの、選択肢の文字 */
const optionsOf = (html: string, label: string) => {
  const select = new RegExp(`<select[^>]*aria-label="${label}"[^>]*>(.*?)</select>`).exec(html)?.[1] ?? '';
  return [...select.matchAll(/<option[^>]*>(.*?)<\/option>/g)].map((match) => match[1]);
};
const PERIOD_LABELS = ['直近7日', '直近30日', '直近6か月', '直近1年', '直近5年', '直近10年'];

describe('振り返り', () => {
  const html = renderReview();

  it('左に室内環境と体調の日数、右に日ごとの体調、その下に曜日と時刻の表を並べる', () => {
    const order = [
      'class="review-top"',
      'class="review-side"',
      'の室内環境',
      'の体調の日数',
      '日ごとの体調',
      '曜日と時刻ごとの温度',
      '曜日と時刻ごとの湿度',
      '曜日と時刻ごとのCO2',
    ].map((part) => html.indexOf(part));
    expect(order).not.toContain(-1);
    expect(order).toEqual([...order].sort((a, b) => a - b));
  });

  it('室内の値は、1つの枠の中に温度・湿度・CO2 の順でまとめる', () => {
    const side = html.slice(html.indexOf('class="review-side"'), html.indexOf('日ごとの体調'));
    const [indoor = ''] = side.split('の体調の日数');
    expect((indoor.match(/<section/g) ?? []).length).toBe(2); // 室内環境と、続く体調の日数の始まり
    const names = [...indoor.matchAll(/class="indoor-stat-name">([^<]*)</g)].map((match) => match[1]);
    expect(names).toEqual(['温度', '湿度', 'CO2']);
  });

  it('室内環境と体調の日数は、どちらも同じプルダウンで期間を選ぶ（初めは直近7日）', () => {
    for (const label of ['室内環境の期間', '体調の日数を数える期間']) {
      expect(optionsOf(html, label)).toEqual(PERIOD_LABELS);
    }
    expect((html.match(/<option value="7d" selected="">/g) ?? []).length).toBe(2);
  });

  it('項目ごとに、平均・最大・最小をプルダウンで選ぶ（初めは平均）', () => {
    for (const metric of ['温度', '湿度', 'CO2']) {
      expect(optionsOf(html, `${metric}の集計`)).toEqual(['平均', '最大', '最小']);
    }
    expect((html.match(/<option value="average" selected="">/g) ?? []).length).toBe(3);
  });
});

describe('室内環境の1項目', () => {
  const summary = (average: number): MetricSummary => ({
    average,
    minimum: { value: 420, ts: '2026-11-04T03:00:00Z' },
    maximum: { value: 1300, ts: '2026-11-03T12:00:00Z' },
    out_of_range_minutes: 0,
  });
  const row = (
    statistic: 'average' | 'maximum' | 'minimum',
    current: MetricSummary | null,
    previous: MetricSummary | null,
    period: '7d' | '30d' = '7d',
  ) => {
    const html = renderView(
      <IndoorStatsRow
        metricKey="co2"
        statistic={statistic}
        onStatisticChange={noop}
        period={period}
        values={{ current, previous, nowMs: NOW }}
      />,
    );
    return text(html.replace(/<select.*?<\/select>/g, ''));
  };

  it('平均と、前の期間との差を出す', () => {
    expect(row('average', summary(700), summary(1000))).toBe('CO2 700 ppm ↓ 30% 先週より');
    expect(row('average', summary(700), summary(1000), '30d')).toContain('前の30日より');
    expect(row('average', summary(700), summary(700))).toContain('先週と同じ');
  });

  it('最大と最小は、いつの値かも出す', () => {
    expect(row('maximum', summary(700), summary(1000))).toBe('CO2 1,300 ppm 先週と同じ 11/3 21:00');
    expect(row('minimum', summary(700), summary(1000))).toBe('CO2 420 ppm 先週と同じ 11/4 12:00');
  });

  it('比べる記録がないときは、そのことを示す', () => {
    expect(row('average', summary(700), null)).toContain('先週の記録はありません');
    expect(row('average', null, null)).toContain('—');
  });
});

describe('日ごとの体調', () => {
  /** <button> を [属性, 中の文字] にする */
  const buttons = (html: string) =>
    [...html.matchAll(/<button([^>]*)>(.*?)<\/button>/g)].map((match) => [match[1] ?? '', text(match[2] ?? '')]);
  const button = (html: string, name: string) => buttons(html).find(([, label]) => label === name)?.[0];

  it('上から、前の月・表示中の月（カレンダーの印を付けたボタン）・次の月を並べる', () => {
    const html = renderReview();
    const nav = /<div class="cal-nav".*?<div class="cal"/.exec(html)?.[0] ?? '';
    expect(buttons(nav).map(([, label]) => label)).toEqual(['前の月', '2026年11月', '次の月']);
    expect(button(nav, '2026年11月')).toContain('aria-label="2026年11月を表示中。年月日を選んで表示する"');
    expect(nav).not.toContain('任意選択');
  });

  it('当月では次の月へ進めず、前の月では進める', () => {
    expect(button(renderReview(), '次の月')).toContain('disabled=""');
    const october = renderReview({ ...CALENDAR, month: '2026-10' });
    expect(button(october, '次の月')).not.toContain('disabled');
    expect(october).toContain('2026年10月');
  });

  it('カレンダーで選べるのは、今日までにする', () => {
    expect(renderReview()).toMatch(/<input[^>]*type="date"[^>]*max="2026-11-05"/);
  });

  it('体調の記録がある日と、これからの日を見分けられる', () => {
    const html = renderReview();
    expect(html).toContain('aria-label="11/4（水）：体調 良い"');
    expect(html).toContain('aria-label="11/3（火）：記録なし"');
    expect(html).not.toContain('data-date="2026-11-06"');
  });
});
