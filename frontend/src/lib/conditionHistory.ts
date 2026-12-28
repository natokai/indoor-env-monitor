/** 体調の画面で読む記録の範囲と、一覧に並べる日（DSN-0085、DSN-0086） */
import { OLDEST_DATE } from './calendar';
import { DAY_MS, shiftIsoDate } from './datetime';

/** 体調の画面の一覧に並べる日数（今日を含む）。すべての記録は「体調の記録」の画面で見る */
export const RECENT_RECORD_DAYS = 30;

/** 日付の範囲（YYYY-MM-DD、両端を含む） */
interface RecordRange {
  from: string;
  to: string;
}

/** lastDate から、新しい順に days 日分 */
function datesBack(lastDate: string, days: number): string[] {
  return Array.from({ length: days }, (_, i) => shiftIsoDate(lastDate, -i));
}

function rangeEndingAt(to: string): RecordRange {
  return { from: shiftIsoDate(to, 1 - RECENT_RECORD_DAYS), to };
}

function isRecent(date: string, today: string): boolean {
  return date >= rangeEndingAt(today).from;
}

export function recentDates(today: string): string[] {
  return datesBack(today, RECENT_RECORD_DAYS);
}

/** 直す日のうち、直近の範囲より前のもの（範囲の中なら null） */
export function olderDateOf(today: string, date: string | null): string | null {
  return date != null && !isRecent(date, today) ? date : null;
}

/** 読む範囲。直近より前の日を直すときは、前に記録した値を探せるように、その日までの30日分も読む */
export function historyRanges(today: string, date: string | null): RecordRange[] {
  const olderDate = olderDateOf(today, date);
  return [rangeEndingAt(today), ...(olderDate ? [rangeEndingAt(olderDate)] : [])];
}

/** その日の記録を読んであるか。読んでいない日を「記録なし」として直すと、ある記録を消してしまう */
export function isDateLoaded(
  { today, olderDate }: { today: string; olderDate: string | null },
  date: string,
): boolean {
  return isRecent(date, today) || date === olderDate;
}

/** さかのぼれる一番古い日から今日まで */
export function allRange(today: string): RecordRange {
  return { from: OLDEST_DATE, to: today };
}

/** 今日から、一番古い記録の日 oldest まで（記録がなければ空） */
export function allDates(today: string, oldest: string | null): string[] {
  if (oldest == null) return [];
  return datesBack(today, Math.round((Date.parse(today) - Date.parse(oldest)) / DAY_MS) + 1);
}
