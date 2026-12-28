/** 「直近7日」から「直近10年」までの期間（DSN-0107）。長さと名前は推移の期間（period.ts）と同じ */
import { DAY_MS, shiftIsoDate, shiftIsoMonths } from './datetime';
import { PERIOD_ORDER, PERIODS, type Period } from './period';

export type RecentPeriod = Exclude<Period, '24h'>;

const isRecentPeriod = (period: Period): period is RecentPeriod => period !== '24h';

export function recentPeriodLabel(period: RecentPeriod): string {
  return `直近${PERIODS[period].label}`;
}

export const RECENT_PERIOD_OPTIONS = PERIOD_ORDER.filter(isRecentPeriod).map((value) => ({
  value,
  label: recentPeriodLabel(value),
}));

/** 比べる相手（すぐ前の同じ長さの期間）の呼び方 */
export function previousPeriodLabel(period: RecentPeriod): string {
  return period === '7d' ? '先週' : `前の${PERIODS[period].label}`;
}

export interface DateRange {
  /** YYYY-MM-DD（両端を含む） */
  fromDate: string;
  toDate: string;
  /** 期間の日数 */
  days: number;
}

/** 1日1件の記録を数える範囲。日数は今日を含めて数え、月数はその月数前の同じ日から */
export function recentDateRange(period: RecentPeriod, today: string): DateRange {
  const { span } = PERIODS[period];
  const fromDate =
    span.kind === 'duration'
      ? shiftIsoDate(today, 1 - Math.round(span.ms / DAY_MS))
      : shiftIsoMonths(today, -span.months);
  const days = Math.round((Date.parse(today) - Date.parse(fromDate)) / DAY_MS) + 1;
  return { fromDate, toDate: today, days };
}

/** 取得の状態のうち、選んだ期間のものだけを使う（切り替えた直後は、前の期間のデータが残っているため） */
export function stateForPeriod<T extends { period: RecentPeriod }, E>(
  state: { data: T | undefined; error: E },
  period: RecentPeriod,
): { data: T | undefined; error: E } {
  return state.data?.period === period ? state : { data: undefined, error: state.error };
}
