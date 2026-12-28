import type { ChartData, ChartDataset, ChartOptions, Plugin, ScriptableContext } from 'chart.js';
import type { AnnotationOptions } from 'chartjs-plugin-annotation';
import { ja } from 'date-fns/locale';
import { useMemo } from 'react';
import { Line } from 'react-chartjs-2';
import type { ConditionMarker, MetricSeries } from '../../lib/chartSeries';
import { CONDITION_COLOR_VARS, CONDITION_LABELS } from '../../lib/conditions';
import { formatFullDate, formatHm, formatMonthDay, zonedParts } from '../../lib/datetime';
import { formatNumber } from '../../lib/format';
import type { MetricDefinition } from '../../lib/metrics';
import { PERIODS, type Period } from '../../lib/period';
import type { ComfortBounds } from '../../lib/thresholds';
import type { ChartPoint } from '../../lib/timeSeries';
import './chartSetup';

const CONDITION_AXIS_ID = 'conditions';
/** 体調の印を置く高さ（非表示の軸 0〜1 のうち、下の方） */
const CONDITION_MARKER_Y = 0.05;
/** これより短い「まだ取り込んでいない時間」は斜線にしない */
const MIN_UNIMPORTED_MS = 5 * 60 * 1000;
/** 「未取り込み」の文字を出す最小の幅（期間に対する割合） */
const MIN_UNIMPORTED_LABEL_FRACTION = 0.07;

/** CO2 の縦軸の下の目安（外気の濃度） */
const OUTDOOR_CO2_PPM = 400;
/** CO2 の基準線の上に、値の文字を出すための余白 */
const LIMIT_LABEL_MARGIN_PPM = 100;

const NO_MARKERS: readonly ConditionMarker[] = [];

declare module 'chart.js' {
  // 型引数は Chart.js の宣言と同じ形にする必要がある
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface PluginOptionsByType<TType> {
    crosshair?: { color: string };
  }
}

/** カーソルの位置（拾った点の時刻）に縦線を引く */
const crosshairPlugin: Plugin<'line', { color: string }> = {
  id: 'crosshair',
  afterDatasetsDraw(chart, _args, options) {
    const first = chart.tooltip?.getActiveElements()[0];
    if (!first) return;
    const { ctx, chartArea } = chart;
    ctx.save();
    ctx.strokeStyle = options.color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(first.element.x, chartArea.top);
    ctx.lineTo(first.element.x, chartArea.bottom);
    ctx.stroke();
    ctx.restore();
  },
};
const CHART_PLUGINS = [crosshairPlugin];

/** CSS の変数から色を読む（ライトとダークで変わる） */
function cssColor(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/** #rrggbb に透明度を付ける（それ以外の形はそのまま返す） */
function withAlpha(color: string, alpha: number): string {
  const match = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(color);
  if (!match) return color;
  const [r, g, b] = match.slice(1).map((hex) => parseInt(hex, 16));
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/** 「まだ取り込んでいない時間」の斜線 */
function stripePattern(color: string): CanvasPattern | string {
  const size = 8;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) return 'transparent';
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(size, 0);
  ctx.moveTo(-size / 2, size / 2);
  ctx.lineTo(size / 2, -size / 2);
  ctx.moveTo(size / 2, size * 1.5);
  ctx.lineTo(size * 1.5, size / 2);
  ctx.stroke();
  return ctx.createPattern(canvas, 'repeat') ?? 'transparent';
}

interface Palette {
  line: string;
  outdoor: string;
  separator: string;
  text: string;
  text2: string;
  text3: string;
  surface: string;
  warn: string;
  warnText: string;
  good: string;
  conditions: Record<ConditionMarker['condition'], string>;
}

function readPalette(colorVar: string): Palette {
  return {
    line: cssColor(colorVar),
    outdoor: cssColor('--outdoor'),
    separator: cssColor('--separator'),
    text: cssColor('--text'),
    text2: cssColor('--text-2'),
    text3: cssColor('--text-3'),
    surface: cssColor('--surface'),
    warn: cssColor('--warn'),
    warnText: cssColor('--warn-text'),
    good: cssColor('--good'),
    conditions: {
      good: cssColor(CONDITION_COLOR_VARS.good),
      normal: cssColor(CONDITION_COLOR_VARS.normal),
      bad: cssColor(CONDITION_COLOR_VARS.bad),
    },
  };
}

export interface TimeSeriesChartProps {
  metric: MetricDefinition;
  /** 基準値（FR-0053）。上限だけなら線、上限と下限があれば帯で示す */
  bounds: ComfortBounds;
  period: Period;
  series: MetricSeries;
  /** 横軸の範囲（UNIX ミリ秒） */
  startMs: number;
  endMs: number;
  /** 最後の記録の時刻。ここから endMs までを斜線にする */
  lastRecordMs: number | null;
}

type LineDataset = ChartDataset<'line', ChartPoint[]>;

/** ツールチップの見出し：その点が表す時刻（粒度で変える） */
function pointTitle(x: number, period: Period): string {
  switch (PERIODS[period].bucket) {
    case 'raw':
      return `${formatMonthDay(x)} ${formatHm(x)}`;
    case '1h':
      return `${formatMonthDay(x)} ${zonedParts(x).hour}時台`;
    case '1d':
      return formatFullDate(x);
  }
}

/** 前後に値のない1点は線にならないので、小さな点で出す */
function isolatedPointRadius(ctx: ScriptableContext<'line'>): number {
  const points = ctx.dataset.data as ChartPoint[];
  const before = points[ctx.dataIndex - 1];
  const after = points[ctx.dataIndex + 1];
  return before?.y == null && after?.y == null ? 2 : 0;
}

/**
 * 推移のグラフ（DSN-0087）。1つの項目の室内（と外）の値を描く。
 * 色は CSS の変数から読むので、外観を切り替えたら key を変えて作り直すこと。
 */
export function TimeSeriesChart({
  metric,
  bounds,
  period,
  series,
  startMs,
  endMs,
  lastRecordMs,
}: TimeSeriesChartProps) {
  // 外観が変わったときは、呼ぶ側が key を変えて作り直す（CSS の変数を読み直す）
  const palette = useMemo(() => readPalette(metric.colorVar), [metric.colorVar]);
  const markers = series.conditionMarkers.length ? series.conditionMarkers : NO_MARKERS;

  const data = useMemo<ChartData<'line', ChartPoint[]>>(() => {
    const datasets: LineDataset[] = [
      {
        label: '室内',
        data: series.indoor,
        borderColor: palette.line,
        backgroundColor: (ctx: ScriptableContext<'line'>) => {
          const area = ctx.chart.chartArea;
          if (!area) return 'transparent';
          const gradient = ctx.chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
          gradient.addColorStop(0, withAlpha(palette.line, 0.24));
          gradient.addColorStop(1, withAlpha(palette.line, 0));
          return gradient;
        },
        fill: 'start',
        borderWidth: 2,
        pointRadius: isolatedPointRadius,
        pointBackgroundColor: palette.line,
        pointHoverRadius: 4.5,
        pointHoverBorderWidth: 2,
        pointHoverBorderColor: palette.surface,
        pointHoverBackgroundColor: palette.line,
        spanGaps: false, // 記録がない時間は空白にする（DSN-0105）
        tension: 0,
      },
    ];
    if (series.outdoor) {
      datasets.push({
        label: '外',
        data: series.outdoor,
        borderColor: palette.outdoor,
        backgroundColor: palette.outdoor,
        borderDash: [4, 4],
        borderWidth: 1.6,
        pointRadius: isolatedPointRadius,
        pointBackgroundColor: palette.outdoor,
        pointHoverRadius: 4.5,
        pointHoverBorderWidth: 2,
        pointHoverBorderColor: palette.surface,
        spanGaps: false,
        tension: 0,
      });
    }
    if (markers.length) {
      const colors = markers.map((m) => palette.conditions[m.condition]);
      datasets.push({
        label: '体調',
        data: markers.map((m) => ({ x: m.x, y: CONDITION_MARKER_Y })),
        yAxisID: CONDITION_AXIS_ID,
        showLine: false,
        pointStyle: 'circle',
        pointBackgroundColor: colors,
        pointBorderColor: palette.surface,
        pointBorderWidth: 1.5,
        pointRadius: 5,
        pointHoverRadius: 7,
      });
    }
    return { datasets };
  }, [series, markers, palette]);

  const annotations = useMemo(() => {
    const result: Record<string, AnnotationOptions> = {};
    if (bounds.min != null) {
      result.band = {
        type: 'box',
        yMin: bounds.min,
        yMax: bounds.max,
        backgroundColor: withAlpha(palette.good, 0.09),
        borderWidth: 0,
        drawTime: 'beforeDatasetsDraw',
      };
    } else {
      result.limit = {
        type: 'line',
        yMin: bounds.max,
        yMax: bounds.max,
        borderColor: palette.warn,
        borderDash: [5, 4],
        borderWidth: 1.5,
        label: {
          display: true,
          content: `${formatNumber(bounds.max)}${metric.unit}`,
          position: 'end',
          yAdjust: -11,
          backgroundColor: 'transparent',
          color: palette.warnText,
          font: { size: 11, weight: 600 },
          padding: 0,
        },
      };
    }
    if (lastRecordMs != null && endMs - lastRecordMs > MIN_UNIMPORTED_MS) {
      const from = Math.max(lastRecordMs, startMs);
      result.unimported = {
        type: 'box',
        xMin: from,
        xMax: endMs,
        backgroundColor: stripePattern(withAlpha(palette.text3, 0.45)),
        borderWidth: 0,
        drawTime: 'beforeDatasetsDraw',
        label: {
          display: (endMs - from) / (endMs - startMs) > MIN_UNIMPORTED_LABEL_FRACTION,
          content: '未取り込み',
          position: { x: 'center', y: 'start' },
          color: palette.text2,
          font: { size: 11, weight: 600 },
        },
      };
    }
    return result;
  }, [metric, bounds, palette, lastRecordMs, startMs, endMs]);

  const options = useMemo<ChartOptions<'line'>>(
    () => ({
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      parsing: false,
      normalized: true,
      interaction: { mode: 'nearestEach', intersect: false },
      layout: { padding: { top: 14 } },
      scales: {
        x: {
          type: 'time',
          min: startMs,
          max: endMs,
          adapters: { date: { locale: ja } },
          time: {
            unit: PERIODS[period].timeUnit,
            displayFormats: { hour: 'H:mm', day: 'M/d', month: 'yyyy/M', year: 'yyyy' },
          },
          ticks: {
            color: palette.text3,
            maxRotation: 0,
            autoSkipPadding: 18,
            stepSize: PERIODS[period].tickStep,
          },
          grid: { color: palette.separator },
          border: { display: false },
        },
        y: {
          suggestedMin: bounds.min ?? OUTDOOR_CO2_PPM,
          suggestedMax: bounds.min == null ? bounds.max + LIMIT_LABEL_MARGIN_PPM : bounds.max,
          ticks: {
            color: palette.text3,
            maxTicksLimit: 6,
            callback: (value) => formatNumber(Number(value)),
          },
          grid: { color: palette.separator },
          border: { display: false },
        },
        // 名前が x・y で始まらない軸は、向き（axis）を指定しないと Chart.js が描画を止める
        [CONDITION_AXIS_ID]: { type: 'linear', axis: 'y', display: false, min: 0, max: 1 },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: palette.surface,
          titleColor: palette.text2,
          bodyColor: palette.text,
          borderColor: palette.separator,
          borderWidth: 1,
          cornerRadius: 10,
          padding: 10,
          usePointStyle: true,
          boxWidth: 8,
          boxHeight: 8,
          titleFont: { weight: 400 },
          bodyFont: { weight: 600 },
          callbacks: {
            title: (items) => {
              const x = items[0]?.parsed.x;
              return x == null ? '' : pointTitle(x, period);
            },
            label: (context) => {
              if (context.dataset.yAxisID === CONDITION_AXIS_ID) {
                const marker = markers[context.dataIndex];
                return marker ? `体調：${CONDITION_LABELS[marker.condition]}` : '';
              }
              const point = context.raw as ChartPoint;
              return `${context.dataset.label ?? ''}  ${formatNumber(point.y, metric.digits)}${metric.unit}`;
            },
            labelColor: (context) => {
              const color =
                context.dataset.yAxisID === CONDITION_AXIS_ID
                  ? palette.conditions[markers[context.dataIndex]?.condition ?? 'good']
                  : (context.dataset.borderColor as string);
              return { borderColor: color, backgroundColor: color, borderWidth: 0, borderRadius: 4 };
            },
          },
        },
        annotation: { annotations },
        crosshair: { color: palette.text2 },
      },
    }),
    [startMs, endMs, period, metric, bounds, palette, markers, annotations],
  );

  return (
    <div className="chart">
      <Line
        data={data}
        options={options}
        plugins={CHART_PLUGINS}
        role="img"
        aria-label={`${metric.label}の推移（${PERIODS[period].label}）`}
      />
    </div>
  );
}
