/** 体調（良い／普通／悪い）の表示と、体温・睡眠時間・メモの入力 */
import type { ConditionLevel, DailyCondition } from '../api/types';

export const CONDITION_LABELS: Readonly<Record<ConditionLevel, string>> = {
  good: '良い',
  normal: '普通',
  bad: '悪い',
};

/** 色（CSS の変数名） */
export const CONDITION_COLOR_VARS: Readonly<Record<ConditionLevel, string>> = {
  good: '--good',
  normal: '--mid',
  bad: '--bad',
};

/** 表示順 */
export const CONDITION_LEVELS: readonly ConditionLevel[] = ['good', 'normal', 'bad'];

export type ConditionCounts = Record<ConditionLevel, number>;

/** 体調ごとの日数（1日1件の記録を数える） */
export function countConditions(records: Iterable<DailyCondition>): ConditionCounts {
  const counts: ConditionCounts = { good: 0, normal: 0, bad: 0 };
  for (const record of records) counts[record.condition] += 1;
  return counts;
}

/** 記録のある日数 */
export function recordedDays(counts: ConditionCounts): number {
  return CONDITION_LEVELS.reduce((sum, level) => sum + counts[level], 0);
}

/** 体調の記録のうち、体温・睡眠時間・メモ */
export type ConditionDetails = Pick<DailyCondition, 'body_temp_c' | 'sleep_hours' | 'memo'>;

/** 前に記録した値がない（または使わない）ときの値 */
export const NO_DETAILS: ConditionDetails = { body_temp_c: null, sleep_hours: null, memo: null };

/**
 * date より前の記録から、項目ごとに値のある一番近い日の値（バックエンドが空欄を埋める FR-0042 と同じ決め方。
 * 体調が「悪い」の日の値も使う）。画面では、読み込んだ記録の中だけで探す。
 */
export function latestDetailsBefore(records: Iterable<DailyCondition>, date: string): ConditionDetails {
  return [...records]
    .filter((record) => record.date < date)
    .sort((a, b) => a.date.localeCompare(b.date))
    .reduce<ConditionDetails>(
      (latest, record) => ({
        body_temp_c: record.body_temp_c ?? latest.body_temp_c,
        sleep_hours: record.sleep_hours ?? latest.sleep_hours,
        memo: record.memo ?? latest.memo,
      }),
      NO_DETAILS,
    );
}

/** date の体調を自動で記録するか（FR-0041・FR-0042。since は始める日。null なら自動では記録しない） */
export function isAutoFilled(date: string, since: string | null): boolean {
  return since != null && date >= since;
}

/** 体温・睡眠時間・メモのどれかに値があるか */
export function hasAnyDetail(details: ConditionDetails): boolean {
  return details.body_temp_c != null || details.sleep_hours != null || details.memo != null;
}

/**
 * 入力欄の体温・睡眠時間・メモの初めの値（DSN-0085）。
 * その日の記録があればその値、なければ latestBefore（前に記録した値。自動で記録しない日は空）。
 */
export function initialConditionDetails(
  record: DailyCondition | null,
  latestBefore: ConditionDetails,
): ConditionDetails {
  if (record == null) return latestBefore;
  return { body_temp_c: record.body_temp_c, sleep_hours: record.sleep_hours, memo: record.memo };
}

export interface StepperLimits {
  min: number;
  max: number;
  step: number;
  /** 未入力から初めて押したときの値 */
  initial: number;
}

// 入力できる範囲（バックエンドの DailyConditionIn・DB の CHECK 制約と同じ）
export const BODY_TEMP_LIMITS: StepperLimits = { min: 34, max: 42, step: 0.1, initial: 36.5 };
export const SLEEP_HOURS_LIMITS: StepperLimits = { min: 0, max: 24, step: 0.5, initial: 7 };
export const MEMO_MAX_LENGTH = 500;

/** 増減ボタンを押したあとの値。未入力（null）なら初めの値にする。小数1桁に丸める */
export function stepValue(
  current: number | null,
  direction: 1 | -1,
  limits: StepperLimits,
): number {
  if (current == null) return limits.initial;
  const next = Math.round((current + direction * limits.step) * 10) / 10;
  return Math.min(limits.max, Math.max(limits.min, next));
}
