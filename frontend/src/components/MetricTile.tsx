import { formatNumber, formatSignedNumber } from '../lib/format';
import { statusText, type MetricDefinition } from '../lib/metrics';
import { valueExtent } from '../lib/stats';
import { isOutOfRange, type ComfortBounds } from '../lib/thresholds';
import type { ChartPoint } from '../lib/timeSeries';
import { Icon } from './Icon';
import { Sparkline } from './Sparkline';

interface MetricTileProps {
  metric: MetricDefinition;
  /** 基準値（FR-0065） */
  bounds: ComfortBounds;
  value: number | null | undefined;
  /** 最後の記録が古い（値を薄くする） */
  stale: boolean;
  /** 外との差（室内 − 外）。比べられないときは null */
  outdoorDifference: number | null;
  /** 過去24時間の生データ（読み込み中は undefined） */
  points: readonly ChartPoint[] | undefined;
  startMs: number;
  endMs: number;
  onOpen: () => void;
}

/** 概要の温度・湿度・CO2 のタイル。押すとその項目の推移を開く（DSN-0084） */
export function MetricTile({
  metric,
  bounds,
  value,
  stale,
  outdoorDifference,
  points,
  startMs,
  endMs,
  onOpen,
}: MetricTileProps) {
  const warn = isOutOfRange(value, bounds);
  const extent = points ? valueExtent(points) : null;
  const difference =
    outdoorDifference == null
      ? null
      : `外より ${formatSignedNumber(outdoorDifference, metric.digits)}${metric.unit}`;
  return (
    <button
      type="button"
      className={`card tile${stale ? ' stale' : ''}`}
      style={{ ['--c' as string]: `var(${metric.textColorVar})` }}
      onClick={onOpen}
      aria-label={`${metric.label} ${formatNumber(value, metric.digits)}${metric.unit}。${difference ? `${difference}。` : ''}推移を見る`}
    >
      <span className="tile-head">
        <span>{metric.label}</span>
        <Icon name="chevron" />
      </span>
      <span className="tile-value">
        {formatNumber(value, metric.digits)}
        <span className="unit">{metric.unit}</span>
      </span>
      {/* 差は状態と同じ行に出す（差のない CO2 のタイルと、折れ線の高さをそろえる） */}
      <span className="tile-status-row">
        <span className={`tile-status${warn ? ' is-warn' : ''}`}>{statusText(metric, value, bounds)}</span>
        {difference && <span className="tile-diff">{difference}</span>}
      </span>
      <Sparkline
        points={points}
        startMs={startMs}
        endMs={endMs}
        colorVar={metric.colorVar}
        limit={bounds.min == null ? bounds.max : null}
      />
      <span className="tile-foot">
        <span>過去24時間</span>
        <span>
          {extent
            ? `${formatNumber(extent.min, metric.digits)}〜${formatNumber(extent.max, metric.digits)}`
            : '—'}
        </span>
      </span>
    </button>
  );
}
