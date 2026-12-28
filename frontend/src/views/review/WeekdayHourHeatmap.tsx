import { useMemo } from 'react';
import type { ComfortRanges } from '../../api/types';
import { WEEKDAYS_MON } from '../../lib/calendar';
import { formatNumber } from '../../lib/format';
import { METRICS, type MetricDefinition, type MetricKey } from '../../lib/metrics';
import {
  buildWeekdayHourGrid,
  HEAT_STEPS,
  heatMidpoint,
  heatScaleOf,
  heatStep,
  type HeatScale,
  type HourlySlot,
  type WeekdayHourGrid,
} from '../../lib/weekdayHour';

interface WeekdayHourHeatmapProps {
  metricKey: MetricKey;
  /** 基準値（FR-0065）。温度・湿度の色の目安に使う */
  ranges: ComfortRanges;
  slots: readonly HourlySlot[];
  /** 表の範囲 [fromMs, toMs) */
  fromMs: number;
  toMs: number;
  weeks: number;
}

/** 曜日と時刻ごとの平均（1項目）。低い側を青、高い側を赤の段階で塗る */
export function WeekdayHourHeatmap({ metricKey, ranges, slots, fromMs, toMs, weeks }: WeekdayHourHeatmapProps) {
  const metric = METRICS[metricKey];
  const scale = heatScaleOf(metric, ranges);
  const grid = useMemo(
    () => buildWeekdayHourGrid(slots, metric.indoor, fromMs, toMs),
    [slots, metric, fromMs, toMs],
  );
  const title = `曜日と時刻ごとの${metric.label}`;

  return (
    <section className="card" aria-label={title}>
      <h2 className="card-title">
        <span className="metric-name">
          <i className="metric-dot" style={{ background: `var(${metric.colorVar})` }} />
          {title}（{metric.unit}）
        </span>
        <span className="sub">直近{weeks}週間</span>
      </h2>
      <p className="lead">
        <Lead metricKey={metricKey} metric={metric} grid={grid} />
      </p>
      <div className="hm-wrap">
        <div className="hm" role="img" aria-label={`${title}の平均の表`}>
          <div />
          {Array.from({ length: 24 }, (_, hour) => (
            <div key={hour} className="hm-x">
              {hour % 3 === 0 ? hour : ''}
            </div>
          ))}
          {grid.cells.map((row, weekday) => (
            <HeatmapRow
              key={weekday}
              label={WEEKDAYS_MON[weekday] ?? ''}
              values={row}
              metric={metric}
              scale={scale}
            />
          ))}
        </div>
      </div>
      <HeatLegend metric={metric} scale={scale} />
    </section>
  );
}

interface LeadProps {
  metricKey: MetricKey;
  metric: MetricDefinition;
  grid: WeekdayHourGrid;
}

/** 一文：CO2 は最も高い時刻と換気の案内、温度・湿度は最も高い時刻と低い時刻 */
function Lead({ metricKey, metric, grid }: LeadProps) {
  const { peakHour, lowHour } = grid;
  if (peakHour == null || lowHour == null) return <>まだ記録がありません。</>;
  if (metricKey === 'co2') {
    return (
      <>
        CO2 の平均が最も高いのは <strong>{peakHour}時ごろ</strong>です。
        {peakHour >= 21 || peakHour < 8
          ? '寝る前に少し換気すると、夜の上がり方をおさえられることがあります。'
          : 'その少し前に換気すると、上がり方をおさえられることがあります。'}
      </>
    );
  }
  return (
    <>
      {metric.label}の平均が最も高いのは <strong>{peakHour}時ごろ</strong>、最も低いのは{' '}
      <strong>{lowHour}時ごろ</strong>です。
    </>
  );
}

interface HeatmapRowProps {
  label: string;
  values: readonly (number | null)[];
  metric: MetricDefinition;
  scale: HeatScale;
}

function HeatmapRow({ label, values, metric, scale }: HeatmapRowProps) {
  return (
    <>
      <div className="hm-l">{label}</div>
      {values.map((value, hour) => (
        <div
          key={hour}
          className={value == null ? 'hm-c' : `hm-c heat-${heatStep(value, scale)}`}
          title={`${label}曜 ${hour}時台：${value == null ? '記録なし' : `平均 ${formatNumber(value, metric.digits)}${metric.unit}`}`}
        />
      ))}
    </>
  );
}

/** 目安の値（整数ならそのまま、そうでなければ項目の桁数で） */
function formatScaleValue(value: number, metric: MetricDefinition): string {
  return formatNumber(value, Number.isInteger(value) ? 0 : metric.digits);
}

/** 色の凡例：6段階と、両端・真ん中（青と赤の境目）の値 */
function HeatLegend({ metric, scale }: { metric: MetricDefinition; scale: HeatScale }) {
  return (
    <div className="heat-legend">
      <div className="heat-scale">
        <span>低い</span>
        <span className="heat-bar" aria-hidden="true">
          {Array.from({ length: HEAT_STEPS }, (_, step) => (
            <i key={step} className={`heat-${step}`} />
          ))}
        </span>
        <span>高い</span>
        <span className="heat-ticks">
          <span>{formatScaleValue(scale.low, metric)}以下</span>
          <span>{formatScaleValue(heatMidpoint(scale), metric)}</span>
          <span>
            {formatScaleValue(scale.high, metric)}
            {metric.unit}以上
          </span>
        </span>
      </div>
      <span className="heat-empty">
        <i aria-hidden="true" />
        記録なし
      </span>
    </div>
  );
}
