/** 基準値の設定（FR-0065）の入力 */
import type { ComfortRanges } from '../api/types';
import { METRIC_ORDER, METRICS, type MetricDefinition } from './metrics';
import { describeInputRule, parseNumberInput, type NumberInputRule } from './numberInput';

export type ComfortField = keyof ComfortRanges;

/** 入力欄の文字 */
export type ComfortDraft = Readonly<Record<ComfortField, string>>;

export interface ComfortRangeError {
  /** 直す入力欄 */
  fields: readonly ComfortField[];
  message: string;
}

export function comfortInputRule({ valid, digits }: MetricDefinition): NumberInputRule {
  return { range: valid, digits };
}

export function toComfortDraft(ranges: ComfortRanges): ComfortDraft {
  return {
    co2_max_ppm: String(ranges.co2_max_ppm),
    temperature_min_c: String(ranges.temperature_min_c),
    temperature_max_c: String(ranges.temperature_max_c),
    humidity_min_pct: String(ranges.humidity_min_pct),
    humidity_max_pct: String(ranges.humidity_max_pct),
  };
}

function metricErrors(metric: MetricDefinition, draft: ComfortDraft): ComfortRangeError[] {
  const rule = comfortInputRule(metric);
  const bounds = [
    { field: metric.comfort.min, name: '下限' },
    { field: metric.comfort.max, name: '上限' },
  ].flatMap(({ field, name }) =>
    field ? [{ field, name, value: parseNumberInput(draft[field], rule) }] : [],
  );
  const invalid = bounds.filter(({ value }) => value == null);
  if (invalid.length > 0) {
    return invalid.map(({ field, name }) => ({
      fields: [field],
      message: `${metric.label}の${name}は、${describeInputRule(rule, metric.unit)}で入力してください`,
    }));
  }
  const [lower, upper] = bounds;
  if (lower?.value == null || upper?.value == null || lower.value < upper.value) return [];
  return [
    {
      fields: [lower.field, upper.field],
      message: `${metric.label}の下限は、上限より小さい値にしてください`,
    },
  ];
}

/** 保存できない入力と、直し方 */
export function comfortRangeErrors(draft: ComfortDraft): ComfortRangeError[] {
  return METRIC_ORDER.flatMap((metric) => metricErrors(METRICS[metric], draft));
}

/** 保存する形にする。1つでも保存できない入力があれば null */
export function toComfortRanges(draft: ComfortDraft): ComfortRanges | null {
  if (comfortRangeErrors(draft).length > 0) return null;
  return {
    co2_max_ppm: Number(draft.co2_max_ppm),
    temperature_min_c: Number(draft.temperature_min_c),
    temperature_max_c: Number(draft.temperature_max_c),
    humidity_min_pct: Number(draft.humidity_min_pct),
    humidity_max_pct: Number(draft.humidity_max_pct),
  };
}

export function isSameComfortRanges(a: ComfortRanges, b: ComfortRanges): boolean {
  return METRIC_ORDER.every((metric) => {
    const { min, max } = METRICS[metric].comfort;
    return a[max] === b[max] && (min == null || a[min] === b[min]);
  });
}
