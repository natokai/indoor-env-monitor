import { describe, expect, it } from 'vitest';
import type { ConditionLevel, DailyCondition, IndoorReading } from '../api/types';
import {
  buildCalendar,
  calendarRange,
  dailyReadingOn,
  formatIsoMonth,
  isSelectableDate,
  isoMonthOf,
  moveIsoMonth,
  OLDEST_DATE,
  shiftIsoMonth,
} from './calendar';

const jst = (iso: string) => `${iso}+09:00`;

function condition(date: string, level: ConditionLevel): DailyCondition {
  return {
    date,
    condition: level,
    body_temp_c: null,
    sleep_hours: null,
    memo: null,
    updated_at: jst(`${date}T08:00:00`),
  };
}

function reading(iso: string, co2: number): IndoorReading {
  return { ts: jst(iso), co2_ppm: co2, temperature_c: 22, humidity_pct: 50 };
}

describe('月の計算', () => {
  it('日付の月を取り出し、「2026年11月」と表す', () => {
    expect(isoMonthOf('2026-11-05')).toBe('2026-11');
    expect(formatIsoMonth('2026-01')).toBe('2026年1月');
  });

  it('前の月と次の月は、年をまたいでも1か月だけ動く', () => {
    expect(shiftIsoMonth('2026-01', -1)).toBe('2025-12');
    expect(shiftIsoMonth('2025-12', 1)).toBe('2026-01');
    expect(shiftIsoMonth('2026-03', -1)).toBe('2026-02');
  });
});

describe('moveIsoMonth', () => {
  it('今月より先と、さかのぼれる一番古い月より前には動かない', () => {
    const today = '2026-11-05';
    expect(moveIsoMonth('2026-10', 1, today)).toBe('2026-11');
    expect(moveIsoMonth('2026-11', 1, today)).toBe('2026-11');
    expect(moveIsoMonth('2026-11', -1, today)).toBe('2026-10');
    expect(moveIsoMonth('2000-01', -1, today)).toBe('2000-01');
  });
});

describe('calendarRange', () => {
  it('その月の1日を含む週の月曜から、6週間分にする', () => {
    // 2026-11-01 は日曜なので、10/26（月）から
    expect(calendarRange('2026-11')).toEqual({ firstDate: '2026-10-26', lastDate: '2026-12-06' });
    // 2027-02-01 は月曜なので、その日から
    expect(calendarRange('2027-02')).toEqual({ firstDate: '2027-02-01', lastDate: '2027-03-14' });
  });

  it('どの月も、月の全部の日が入る', () => {
    for (let i = 0; i < 48; i += 1) {
      const month = shiftIsoMonth('2024-01', i);
      const { firstDate, lastDate } = calendarRange(month);
      expect(firstDate <= `${month}-01`).toBe(true);
      expect(lastDate >= `${shiftIsoMonth(month, 1)}-01`).toBe(true);
    }
  });
});

describe('buildCalendar', () => {
  const cells = buildCalendar([condition('2026-11-01', 'bad')], '2026-11', '2026-11-05');
  const cell = (date: string) => cells.find((c) => c.date === date);

  it('月によって高さが変わらないように、いつも6週間分を並べる', () => {
    expect(cells).toHaveLength(42);
    expect(buildCalendar([], '2027-02', '2027-03-20')).toHaveLength(42);
    expect(cells[0]?.date).toBe('2026-10-26');
  });

  it('体調・今日・これからの日を示す', () => {
    expect(cell('2026-11-01')).toMatchObject({ label: '11/1', condition: 'bad' });
    expect(cell('2026-11-02')?.condition).toBeNull();
    expect(cells.filter((c) => c.isToday).map((c) => c.date)).toEqual(['2026-11-05']);
    expect(cell('2026-11-05')?.isFuture).toBe(false);
    expect(cell('2026-11-06')?.isFuture).toBe(true);
  });

  it('前後の月の日を見分けられるようにする', () => {
    expect(cell('2026-10-31')?.isOutside).toBe(true);
    expect(cell('2026-11-30')?.isOutside).toBe(false);
    expect(cell('2026-12-01')).toMatchObject({ isOutside: true, label: '12/1' });
  });
});

describe('isSelectableDate', () => {
  it('古すぎる日・これからの日・日付でない文字は選べない', () => {
    const today = '2026-11-05';
    expect(isSelectableDate(today, today)).toBe(true);
    expect(isSelectableDate(OLDEST_DATE, today)).toBe(true);
    expect(isSelectableDate('2026-11-06', today)).toBe(false);
    expect(isSelectableDate('1999-12-31', today)).toBe(false);
    expect(isSelectableDate('', today)).toBe(false);
  });
});

describe('dailyReadingOn', () => {
  it('finds the daily average of the date in Japan time', () => {
    const daily = [reading('2026-11-01T00:00:00', 700), reading('2026-11-02T00:00:00', 800)];

    expect(dailyReadingOn(daily, '2026-11-02')?.co2_ppm).toBe(800);
    expect(dailyReadingOn(daily, '2026-11-03')).toBeUndefined();
  });
});
