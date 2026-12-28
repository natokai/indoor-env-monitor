/** 日時の表示と変換。表示は DISPLAY_TIME_ZONE で行う。 */
import { DISPLAY_TIME_ZONE } from '../config';

export const MINUTE_MS = 60_000;
export const HOUR_MS = 60 * MINUTE_MS;
export const DAY_MS = 24 * HOUR_MS;

/** 曜日（日曜始まり。Date の getDay() と同じ順） */
export const WEEKDAY_LABELS = ['日', '月', '火', '水', '木', '金', '土'] as const;

const partsFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: DISPLAY_TIME_ZONE,
  year: 'numeric',
  month: 'numeric',
  day: 'numeric',
  hour: 'numeric',
  minute: 'numeric',
  weekday: 'short',
  hourCycle: 'h23',
});

const offsetFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: DISPLAY_TIME_ZONE,
  timeZoneName: 'longOffset',
});

const WEEKDAY_INDEX: Readonly<Record<string, number>> = {
  Sun: 0,
  Mon: 1,
  Tue: 2,
  Wed: 3,
  Thu: 4,
  Fri: 5,
  Sat: 6,
};

/** DISPLAY_TIME_ZONE での年月日・時刻・曜日 */
export interface ZonedParts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  /** 0＝日曜 … 6＝土曜 */
  weekday: number;
}

export function zonedParts(value: number | Date): ZonedParts {
  const parts = partsFormatter.formatToParts(value);
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((part) => part.type === type)?.value ?? '';
  return {
    year: Number(get('year')),
    month: Number(get('month')),
    day: Number(get('day')),
    hour: Number(get('hour')),
    minute: Number(get('minute')),
    weekday: WEEKDAY_INDEX[get('weekday')] ?? 0,
  };
}

const pad2 = (n: number) => String(n).padStart(2, '0');

/** 例：「9:05」 */
export function formatHm(value: number | Date): string {
  const p = zonedParts(value);
  return `${p.hour}:${pad2(p.minute)}`;
}

/** 例：「2026/11/05 09:05」（表に縦に並べても桁がそろう） */
export function formatDateTime(value: number | Date): string {
  const p = zonedParts(value);
  return `${formatPaddedDate(value)} ${pad2(p.hour)}:${pad2(p.minute)}`;
}

/** 例：「11月5日」 */
export function formatMonthDay(value: number | Date): string {
  const p = zonedParts(value);
  return `${p.month}月${p.day}日`;
}

/** 例：「2026年11月5日」 */
export function formatFullDate(value: number | Date): string {
  const p = zonedParts(value);
  return `${p.year}年${p.month}月${p.day}日`;
}

/**
 * 記録の時刻。今日なら「9:05」、今年なら「11/5 9:05」、それより前なら「2025/11/5 9:05」
 */
export function formatRecordTime(value: number, now: number): string {
  if (toIsoDate(value) === toIsoDate(now)) return formatHm(value);
  return `${formatDateNear(value, now)} ${formatHm(value)}`;
}

/**
 * 区切りの平均（1時間・1日）が表す時間。日付は formatRecordTime と同じく今日なら省き、今年でなければ年も出す。
 * 例：「13時台」「11/22 13時台」「11/22」「2025/11/22」
 */
export function formatBucketTime(value: number, bucket: '1h' | '1d', now: number): string {
  if (bucket === '1d') return formatDateNear(value, now);
  const hour = `${zonedParts(value).hour}時台`;
  return toIsoDate(value) === toIsoDate(now) ? hour : `${formatDateNear(value, now)} ${hour}`;
}

/** 今年なら「11/22」、それより前なら「2025/11/22」 */
function formatDateNear(value: number, now: number): string {
  const p = zonedParts(value);
  return p.year === zonedParts(now).year ? `${p.month}/${p.day}` : `${p.year}/${p.month}/${p.day}`;
}

/** 例：「たった今」「5分前」「3時間前」「2日前」 */
export function formatRelative(value: number, now: number): string {
  const minutes = Math.round((now - value) / MINUTE_MS);
  if (minutes < 1) return 'たった今';
  if (minutes < 60) return `${minutes}分前`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}時間前`;
  return `${Math.floor(hours / 24)}日前`;
}

/** 例：「45分」「2時間」「1時間30分」 */
export function formatDuration(minutes: number): string {
  const total = Math.round(minutes);
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h === 0) return `${m}分`;
  return m === 0 ? `${h}時間` : `${h}時間${m}分`;
}

/** DISPLAY_TIME_ZONE での日付（YYYY-MM-DD） */
export function toIsoDate(value: number | Date): string {
  const p = zonedParts(value);
  return `${p.year}-${pad2(p.month)}-${pad2(p.day)}`;
}

/** 例：「2026/11/05」 */
export function formatPaddedDate(value: number | Date): string {
  return formatIsoDate(toIsoDate(value));
}

/** DISPLAY_TIME_ZONE での今日の日付（YYYY-MM-DD） */
export function todayIsoDate(now: Date = new Date()): string {
  return toIsoDate(now);
}

function parseIsoDate(isoDate: string): [number, number, number] {
  const [y = NaN, m = NaN, d = NaN] = isoDate.split('-').map(Number);
  return [y, m, d];
}

/** 日付（YYYY-MM-DD）を days 日ずらす */
export function shiftIsoDate(isoDate: string, days: number): string {
  const [y, m, d] = parseIsoDate(isoDate);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

/**
 * 日付（YYYY-MM-DD）を months か月ずらす。ずらした先の月にない日（31日など）は月末にする
 */
export function shiftIsoMonths(isoDate: string, months: number): string {
  const [y, m, d] = parseIsoDate(isoDate);
  const firstOfMonth = new Date(Date.UTC(y, m - 1 + months, 1));
  const year = firstOfMonth.getUTCFullYear();
  const month = firstOfMonth.getUTCMonth();
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return new Date(Date.UTC(year, month, Math.min(d, lastDay))).toISOString().slice(0, 10);
}

/** 日付（YYYY-MM-DD）の曜日（0＝日曜 … 6＝土曜） */
export function isoDateWeekday(isoDate: string): number {
  const [y, m, d] = parseIsoDate(isoDate);
  return new Date(Date.UTC(y, m - 1, d)).getUTCDay();
}

/** 日付（YYYY-MM-DD）を「2026/11/05」にする */
export function formatIsoDate(isoDate: string): string {
  return isoDate.replaceAll('-', '/');
}

/** 日付（YYYY-MM-DD）を「11/5（木）」にする */
export function formatIsoDateShort(isoDate: string): string {
  const [, m, d] = parseIsoDate(isoDate);
  return `${m}/${d}（${WEEKDAY_LABELS[isoDateWeekday(isoDate)]}）`;
}

/** 今年の日付なら「11/5（木）」、ほかの年なら「2025/11/5（水）」 */
export function formatIsoDateNear(isoDate: string, today: string): string {
  const [year] = parseIsoDate(isoDate);
  const [currentYear] = parseIsoDate(today);
  return year === currentYear ? formatIsoDateShort(isoDate) : `${year}/${formatIsoDateShort(isoDate)}`;
}

/** 日付（YYYY-MM-DD）を「11月5日 木曜日」にする */
export function formatIsoDateLong(isoDate: string): string {
  const [, m, d] = parseIsoDate(isoDate);
  return `${m}月${d}日 ${WEEKDAY_LABELS[isoDateWeekday(isoDate)]}曜日`;
}

/** DISPLAY_TIME_ZONE の UTC からのずれ（例：「+09:00」） */
function utcOffset(value: Date): string {
  const name = offsetFormatter.formatToParts(value).find((p) => p.type === 'timeZoneName')?.value;
  // "GMT+09:00" の形。UTC そのものは "GMT" になる
  const offset = name?.replace('GMT', '') ?? '';
  return offset === '' ? '+00:00' : offset;
}

/** DISPLAY_TIME_ZONE での「その日の hour 時」を UNIX ミリ秒にする（hour は 0〜23） */
export function zonedDateToEpochMs(isoDate: string, hour: number): number {
  const hh = pad2(hour);
  const approx = new Date(`${isoDate}T${hh}:00:00Z`);
  return Date.parse(`${isoDate}T${hh}:00:00${utcOffset(approx)}`);
}
