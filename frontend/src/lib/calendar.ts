/** 日ごとの体調のカレンダー（FR-0059）。月は YYYY-MM で表す */
import type { ConditionLevel, DailyCondition, IndoorReading } from '../api/types';
import { isoDateWeekday, shiftIsoDate, shiftIsoMonths, toIsoDate, WEEKDAY_LABELS } from './datetime';

/** 月曜始まりの曜日（カレンダー・曜日と時刻の表） */
export const WEEKDAYS_MON = [1, 2, 3, 4, 5, 6, 0].map((d) => WEEKDAY_LABELS[d] ?? '');

/** 画面でさかのぼれる一番古い日 */
export const OLDEST_DATE = '2000-01-01';

/** どの月も6週間分を並べる（月を変えても、枠の高さを変えないため） */
const CALENDAR_DAYS = 6 * 7;

export function isoMonthOf(isoDate: string): string {
  return isoDate.slice(0, 7);
}

const firstDateOf = (month: string) => `${month}-01`;

export function shiftIsoMonth(month: string, months: number): string {
  return isoMonthOf(shiftIsoMonths(firstDateOf(month), months));
}

/** 表示する月を動かす。さかのぼれる一番古い月から今月までに収める */
export function moveIsoMonth(month: string, months: number, today: string): string {
  const moved = shiftIsoMonth(month, months);
  if (moved > isoMonthOf(today)) return isoMonthOf(today);
  return moved < isoMonthOf(OLDEST_DATE) ? isoMonthOf(OLDEST_DATE) : moved;
}

/** 例：「2026年11月」 */
export function formatIsoMonth(month: string): string {
  const [year, monthOfYear] = month.split('-').map(Number);
  return `${year}年${monthOfYear}月`;
}

/** カレンダーで選べる日か（さかのぼれる一番古い日から今日まで） */
export function isSelectableDate(isoDate: string, today: string): boolean {
  return isoDate >= OLDEST_DATE && isoDate <= today;
}

export interface CalendarRange {
  /** YYYY-MM-DD（両端を含む） */
  firstDate: string;
  lastDate: string;
}

/** その月のカレンダーに並べる日（1日を含む週の月曜から） */
export function calendarRange(month: string): CalendarRange {
  const first = firstDateOf(month);
  const sinceMonday = (isoDateWeekday(first) + 6) % 7;
  const firstDate = shiftIsoDate(first, -sinceMonday);
  return { firstDate, lastDate: shiftIsoDate(firstDate, CALENDAR_DAYS - 1) };
}

export interface CalendarCell {
  date: string;
  /** 日（1日だけ「12/1」のように月も付ける） */
  label: string;
  condition: ConditionLevel | null;
  isToday: boolean;
  isFuture: boolean;
  /** 前後の月の日 */
  isOutside: boolean;
}

export function buildCalendar(
  conditions: readonly DailyCondition[],
  month: string,
  today: string,
): CalendarCell[] {
  const levels = new Map(conditions.map((c) => [c.date, c.condition]));
  const { firstDate } = calendarRange(month);
  return Array.from({ length: CALENDAR_DAYS }, (_, i) => {
    const date = shiftIsoDate(firstDate, i);
    const [, monthOfYear, day] = date.split('-').map(Number);
    return {
      date,
      label: day === 1 ? `${monthOfYear}/1` : String(day),
      condition: levels.get(date) ?? null,
      isToday: date === today,
      isFuture: date > today,
      isOutside: isoMonthOf(date) !== month,
    };
  });
}

/** その日の1日平均（記録がなければ undefined） */
export function dailyReadingOn(daily: readonly IndoorReading[], date: string): IndoorReading | undefined {
  return daily.find((row) => toIsoDate(Date.parse(row.ts)) === date);
}
