import { describe, expect, it } from 'vitest';
import { allDates, allRange, historyRanges, isDateLoaded } from './conditionHistory';

const TODAY = '2026-11-05';

describe('historyRanges', () => {
  it('直近30日を読む', () => {
    expect(historyRanges(TODAY, null)).toEqual([{ from: '2026-10-07', to: TODAY }]);
    expect(historyRanges(TODAY, '2026-10-07')).toHaveLength(1);
  });

  it('それより前の日を直すときは、その日までの30日分も読む（前に記録した値を入れるため）', () => {
    expect(historyRanges(TODAY, '2026-10-06')).toEqual([
      { from: '2026-10-07', to: TODAY },
      { from: '2026-09-07', to: '2026-10-06' },
    ]);
  });
});

describe('isDateLoaded', () => {
  const history = { today: TODAY, olderDate: null };

  it('読んでいない日を、記録のない日として入力欄に出さない（上書きで記録を消さないため）', () => {
    expect(isDateLoaded(history, '2026-10-07')).toBe(true);
    expect(isDateLoaded(history, '2026-10-06')).toBe(false);
    expect(isDateLoaded({ ...history, olderDate: '2026-10-06' }, '2026-10-06')).toBe(true);
    expect(isDateLoaded({ ...history, olderDate: '2026-10-06' }, '2026-09-01')).toBe(false);
  });
});

describe('すべての記録', () => {
  it('さかのぼれる一番古い日から今日までを読む', () => {
    expect(allRange(TODAY)).toEqual({ from: '2000-01-01', to: TODAY });
  });

  it('今日から一番古い記録の日まで、記録のない日も含めて新しい順に並べる', () => {
    expect(allDates(TODAY, '2026-11-02')).toEqual(['2026-11-05', '2026-11-04', '2026-11-03', '2026-11-02']);
  });

  it('何年分あっても、途中で切らない', () => {
    const dates = allDates(TODAY, '2016-11-05');
    expect(dates).toHaveLength(3653);
    expect(dates.at(-1)).toBe('2016-11-05');
  });

  it('記録がなければ、並べる日はない', () => {
    expect(allDates(TODAY, null)).toEqual([]);
  });
});
