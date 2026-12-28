import { useId } from 'react';
import { valueExtent } from '../lib/stats';
import type { ChartPoint } from '../lib/timeSeries';

interface SparklineProps {
  /** 読み込み中は undefined */
  points: readonly ChartPoint[] | undefined;
  startMs: number;
  endMs: number;
  /** 線の色（CSS の変数名） */
  colorVar: string;
  /** 範囲に入っていれば、基準線を引く（CO2 の上限） */
  limit: number | null;
}

// SVG は縦横に引き伸ばして描く（線の太さは vector-effect で保つ）
const W = 1000;
const H = 100;

/** 概要のタイルの小さな折れ線（過去24時間）。記録がない時間は線を切る */
export function Sparkline({ points, startMs, endMs, colorVar, limit }: SparklineProps) {
  const gradientId = useId();
  if (!points) return <span className="spark" aria-hidden="true" />;
  const extent = valueExtent(points);
  if (!extent) return <span className="spark spark--empty">記録なし</span>;

  const pad = (extent.max - extent.min) * 0.12 || 1;
  const low = extent.min - pad;
  const high = extent.max + pad;
  const x = (t: number) => ((t - startMs) / (endMs - startMs)) * W;
  const y = (v: number) => (1 - (v - low) / (high - low)) * H;

  const segments: { x: number; y: number }[][] = [];
  let current: { x: number; y: number }[] | null = null;
  for (const p of points) {
    if (p.y == null) {
      current = null;
      continue;
    }
    if (!current) {
      current = [];
      segments.push(current);
    }
    current.push({ x: x(p.x), y: y(p.y) });
  }
  const line = (seg: { x: number; y: number }[]) =>
    seg.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('');
  const lastSegment = segments[segments.length - 1];
  const last = lastSegment?.[lastSegment.length - 1];
  const color = `var(${colorVar})`;

  return (
    <span className="spark" aria-hidden="true">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: color, stopOpacity: 0.22 }} />
            <stop offset="1" style={{ stopColor: color, stopOpacity: 0 }} />
          </linearGradient>
        </defs>
        {limit != null && limit > low && limit < high && (
          <line x1={0} x2={W} y1={y(limit)} y2={y(limit)} className="spark-limit" vectorEffect="non-scaling-stroke" />
        )}
        {segments.map((seg, i) => {
          const first = seg[0];
          const end = seg[seg.length - 1];
          if (!first || !end) return null;
          return (
            <g key={i}>
              <path d={`${line(seg)}L${end.x.toFixed(1)} ${H}L${first.x.toFixed(1)} ${H}Z`} fill={`url(#${gradientId})`} />
              <path d={line(seg)} fill="none" style={{ stroke: color }} strokeWidth={1.8} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
            </g>
          );
        })}
        {last && (
          <line x1={last.x} x2={W} y1={last.y} y2={last.y} className="spark-tail" vectorEffect="non-scaling-stroke" />
        )}
      </svg>
      {last && (
        <i
          className="spark-dot"
          style={{ left: `${(last.x / W) * 100}%`, top: `${(last.y / H) * 100}%`, background: color }}
        />
      )}
    </span>
  );
}
