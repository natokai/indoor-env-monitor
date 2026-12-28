import { describe, expect, it } from 'vitest';
import type { DailyCondition } from '../api/types';
import type { ConditionHistory } from '../hooks/useConditionHistory';
import { renderView } from '../test/renderView';
import { ConditionBreakdown } from './health/ConditionBreakdown';
import { AllRecords } from './HealthRecordsView';
import { HealthContent } from './HealthView';

const TODAY = '2026-11-05';

function record(date: string, memo: string | null = null): DailyCondition {
  return {
    date,
    condition: 'good',
    body_temp_c: 36.5,
    sleep_hours: 7,
    memo,
    updated_at: '2026-11-05T00:00:00Z',
  };
}

const byDate = (...rows: DailyCondition[]) => new Map(rows.map((row) => [row.date, row]));

const HISTORY: ConditionHistory = {
  today: TODAY,
  olderDate: null,
  byDate: byDate(record(TODAY, '1行目\n2行目'), record('2026-10-10', '古い日')),
};

const rowCount = (html: string) => (html.match(/class="list-btn"/g) ?? []).length;
const titles = (html: string) =>
  [...html.matchAll(/<h2[^>]*>(.*?)<\/h2>/g)].map((match) =>
    (match[1] ?? '')
      .replace(/<select.*?<\/select>/g, '')
      .replace(/<[^>]+>/g, ' ')
      .trim(),
  );

describe('体調', () => {
  it('左に今日の入力、右に体調の割合とこれまでの記録を並べる', () => {
    const html = renderView(<HealthContent history={HISTORY} />);
    const [left = '', right = ''] = html.split('<div class="health-side">');
    expect(html).toMatch(/^<div class="health">/);
    expect(titles(left)[0]).toMatch(/^今日/);
    expect(titles(left)).toHaveLength(1);
    expect(titles(right).map((title) => title.split(' ')[0])).toEqual(['の体調', 'これまでの記録']);
  });

  it('体調の割合は、期間をプルダウンで選ぶ（初めは直近30日）', () => {
    const html = renderView(<HealthContent history={HISTORY} />);
    const select = /<select[^>]*aria-label="体調の割合の期間"[^>]*>(.*?)<\/select>/.exec(html)?.[1] ?? '';
    expect([...select.matchAll(/<option[^>]*>(.*?)<\/option>/g)].map((match) => match[1])).toEqual([
      '直近7日',
      '直近30日',
      '直近6か月',
      '直近1年',
      '直近5年',
      '直近10年',
    ]);
    expect(select).toContain('<option value="30d" selected="">');
  });

  it('体調ごとの日数を出す', () => {
    const html = renderView(<ConditionBreakdown counts={{ good: 2, normal: 0, bad: 1 }} />);
    expect(html).toContain('良い 2日');
    expect(html).toContain('普通 0日');
    expect(html).toContain('悪い 1日');
  });

  it('メモは、右下をつまんで上下に伸び縮みできる複数行の欄にする', () => {
    const html = renderView(<HealthContent history={HISTORY} />);
    expect(html).toMatch(/<textarea[^>]*maxLength="500"[^>]*>1行目\n2行目<\/textarea>/);
    expect(html).not.toMatch(/<input[^>]*type="text"/);
  });

  it('これまでの記録は30日分を並べ、10日分が見える高さの中でスクロールさせる', () => {
    const html = renderView(<HealthContent history={HISTORY} />);
    expect(rowCount(html)).toBe(30);
    expect(html).toContain('2026/10/07');
    expect(html).not.toContain('2026/10/06');
    expect(html).toMatch(/<div class="list-window" style="--visible-rows:10">/);
  });

  it('これまでの記録の日付は、今日と昨日も含めて、年/月/日で出す', () => {
    const html = renderView(<HealthContent history={HISTORY} />);
    const labels = [...html.matchAll(/class="li-title(?: muted)?">([^<]*)/g)].map((match) => match[1]);
    expect(labels).toHaveLength(30);
    expect(labels.slice(0, 3)).toEqual(['2026/11/05', '2026/11/04', '2026/11/03']);
    for (const label of labels) expect(label).toMatch(/^\d{4}\/\d{2}\/\d{2}$/);
  });

  it('すべての記録は「全て表示」から開く', () => {
    const html = renderView(<HealthContent history={HISTORY} />);
    expect(html).toMatch(/<a[^>]*href="#health-records"[^>]*>全て表示/);
    expect(html).not.toContain('それ以降を表示');
  });

  it('選んだ日があれば、その日を入力欄に出す', () => {
    const html = renderView(<HealthContent history={HISTORY} />, {}, { conditionDate: '2026-10-10' });
    expect(titles(html)[0]).toMatch(/^10\/10/);
    expect(html).toContain('古い日</textarea>');
    expect(html).toContain('今日に戻る');
  });

  it('30日より前の日も入力欄に出し、一覧は直近30日のままにする', () => {
    const history = { ...HISTORY, olderDate: '2025-08-01', byDate: byDate(record('2025-08-01', '去年の日')) };
    const html = renderView(<HealthContent history={history} />, {}, { conditionDate: '2025-08-01' });
    expect(titles(html)[0]).toMatch(/^2025\/8\/1/);
    expect(html).toContain('去年の日</textarea>');
    expect(rowCount(html)).toBe(30);
  });

  it('選んだ日の記録をまだ読んでいなければ、空の入力欄を出さない', () => {
    const html = renderView(<HealthContent history={HISTORY} />, {}, { conditionDate: '2025-08-01' });
    expect(html).not.toContain('<textarea');
    expect(html).toContain('読み込み中');
  });
});

describe('体調の記録（すべて）', () => {
  const headers = (html: string) => [...html.matchAll(/<th scope="col">(.*?)<\/th>/g)].map((match) => match[1]);
  const dates = (html: string) => [...html.matchAll(/class="row-btn"[^>]*>(.*?)<\/button>/g)].map((match) => match[1]);

  it('今日から一番古い記録の日まで、記録のない日も含めて、年/月/日で出す', () => {
    const html = renderView(
      <AllRecords today={TODAY} records={[record('2026-11-02', '最初の日'), record(TODAY, '今日のメモ')]} />,
    );
    expect(dates(html)).toEqual(['2026/11/05', '2026/11/04', '2026/11/03', '2026/11/02']);
    expect(html).toContain('最初の日');
    expect(html).toContain('今日のメモ');
    expect(html.match(/記録なし/g)).toHaveLength(2);
  });

  it('見出しの行を付けた表を、枠の中でスクロールさせる', () => {
    const html = renderView(<AllRecords today={TODAY} records={[record(TODAY)]} />);
    expect(html).toContain('class="scroll-table"');
    expect(headers(html)).toEqual(['日付', '体調', '体温', '睡眠', 'メモ']);
  });

  it('長くても、全体の日数分のスクロールを初めから用意し、見える分だけを描く', () => {
    const html = renderView(<AllRecords today={TODAY} records={[record('2016-11-05')]} />);
    expect(html).toContain('aria-rowcount="3654"');
    expect(dates(html).length).toBeLessThan(100);
  });

  it('記録がなければ、そのことを示す', () => {
    const html = renderView(<AllRecords today={TODAY} records={[]} />);
    expect(html).toContain('まだ記録がありません');
    expect(html).not.toContain('<table');
  });
});
