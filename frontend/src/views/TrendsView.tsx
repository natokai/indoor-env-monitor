import { useMemo } from 'react';
import type { DifferenceSummary } from '../api/types';
import { useApp } from '../app/context';
import { TimeSeriesChart } from '../components/charts/TimeSeriesChart';
import { PageHeader } from '../components/PageHeader';
import { PeriodPicker } from '../components/PeriodPicker';
import { Segmented } from '../components/Segmented';
import { Skeleton } from '../components/Skeleton';
import { useChartData } from '../hooks/useChartData';
import { buildMetricSeries } from '../lib/chartSeries';
import { CONDITION_COLOR_VARS, CONDITION_LABELS, CONDITION_LEVELS } from '../lib/conditions';
import { formatBucketTime, formatDuration, formatRecordTime, MINUTE_MS } from '../lib/datetime';
import { formatNumber, formatSignedNumber } from '../lib/format';
import { boundsOf, describeOutOfRange, METRIC_ORDER, METRICS, type MetricDefinition } from '../lib/metrics';
import { PERIODS, type DifferenceBucket } from '../lib/period';
import { isOutOfRange } from '../lib/thresholds';

const METRIC_OPTIONS = METRIC_ORDER.map((key) => ({ value: key, label: METRICS[key].label }));

const DIFFERENCE_BASIS_LABELS: Readonly<Record<DifferenceBucket, string>> = {
  '1h': '1時間平均どうし',
  '1d': '1日平均どうし',
};

/** 推移（DSN-0087）：1つの項目を期間で切り替えて、数値とグラフで見る */
export function TrendsView() {
  const { dataVersion, snapshot, scheme, trendMetric, setTrendMetric, trendPeriod, setTrendPeriod } =
    useApp();
  const { data, error } = useChartData(trendPeriod, dataVersion);
  const metric = METRICS[trendMetric];
  const ranges = snapshot.data?.settings.comfort_ranges;
  const bounds = useMemo(() => ranges && boundsOf(metric, ranges), [metric, ranges]);
  const lastRecordTs = snapshot.data?.indoor?.ts;

  // 期間を切り替えた直後は前の期間のデータが残っているので、データの期間で描く
  const period = data?.period ?? trendPeriod;
  const series = useMemo(() => (data ? buildMetricSeries(trendMetric, data) : undefined), [data, trendMetric]);
  // 数値はバックエンドが生データから計算する（DSN-0032）。最高・最低の時刻は実際の記録の時刻
  const stats = data && bounds ? metric.summary(data.summary) : null;
  const when = (ts: string) => (data ? formatRecordTime(Date.parse(ts), data.range.endMs) : '');
  const lastRecordMs = lastRecordTs ? Date.parse(lastRecordTs) : null;
  const hasUnimported = data != null && lastRecordMs != null && lastRecordMs < data.range.endMs - 5 * MINUTE_MS;
  const hasGap = series?.indoor.some((p) => p.y == null) ?? false;
  const hasOutdoorGap = series?.outdoor?.some((p) => p.y == null) ?? false;
  // 外との差も、バックエンドがグラフの点と同じ区切りの平均どうしで計算する（DSN-0033）
  const difference = data && metric.difference ? metric.difference(data.difference) : undefined;

  return (
    <>
      <PageHeader eyebrow="推移" title={metric.label} />
      <div className="controls">
        <Segmented label="項目" options={METRIC_OPTIONS} value={trendMetric} onChange={setTrendMetric} />
        <PeriodPicker value={trendPeriod} onChange={setTrendPeriod} />
      </div>

      {error && (
        <p className="banner" role="alert">
          グラフのデータを取得できません（{error.message}）
        </p>
      )}

      <section className="card" aria-labelledby="page-title">
        {stats && bounds ? (
          <div className="stats">
            <div className="stat">
              <div className="stat-label">平均</div>
              <div className="stat-value">
                {formatNumber(stats.average, metric.digits)}
                <span className="unit">{metric.unit}</span>
              </div>
              <div className="stat-sub">{PERIODS[period].label}</div>
            </div>
            <div className="stat">
              <div className="stat-label">最高</div>
              <div className={`stat-value${isOutOfRange(stats.maximum.value, bounds) ? ' is-warn' : ''}`}>
                {formatNumber(stats.maximum.value, metric.digits)}
                <span className="unit">{metric.unit}</span>
              </div>
              <div className="stat-sub">{when(stats.maximum.ts)}</div>
            </div>
            <div className="stat">
              <div className="stat-label">最低</div>
              <div className={`stat-value${isOutOfRange(stats.minimum.value, bounds) ? ' is-warn' : ''}`}>
                {formatNumber(stats.minimum.value, metric.digits)}
                <span className="unit">{metric.unit}</span>
              </div>
              <div className="stat-sub">{when(stats.minimum.ts)}</div>
            </div>
            <div className="stat">
              <div className="stat-label">基準を外れた時間</div>
              <div className={`stat-value${stats.out_of_range_minutes > 0 ? ' is-warn' : ''}`}>
                {formatDuration(stats.out_of_range_minutes)}
              </div>
              <div className="stat-sub">{describeOutOfRange(metric, bounds)}</div>
            </div>
          </div>
        ) : (
          data && bounds && <p className="muted stats-empty">この期間の記録はありません。</p>
        )}
        {stats && data && difference !== undefined && (
          <DifferenceStats
            metric={metric}
            summary={difference}
            bucket={PERIODS[period].differenceBucket}
            nowMs={data.range.endMs}
          />
        )}

        <div className="legend">
          <span>
            <i className="sw" style={{ background: `var(${metric.colorVar})` }} />
            室内
          </span>
          {metric.outdoor && (
            <span>
              <i className="sw sw-dash" />外
            </span>
          )}
          {bounds && (
            <span>
              {bounds.min == null ? (
                <>
                  <i className="sw sw-ref" />
                  基準 {formatNumber(bounds.max)}
                  {metric.unit}
                </>
              ) : (
                <>
                  <i className="sw sw-band" />
                  快適な範囲
                </>
              )}
            </span>
          )}
          {PERIODS[period].showConditions &&
            CONDITION_LEVELS.map((level) => (
              <span key={level}>
                <i className="sw sw-dot" style={{ background: `var(${CONDITION_COLOR_VARS[level]})` }} />
                体調：{CONDITION_LABELS[level]}
              </span>
            ))}
        </div>

        {data && series && bounds ? (
          <TimeSeriesChart
            key={`${scheme}-${trendMetric}`}
            metric={metric}
            bounds={bounds}
            period={period}
            series={series}
            startMs={data.range.startMs}
            endMs={data.range.endMs}
            lastRecordMs={lastRecordMs}
          />
        ) : (
          <Skeleton height={320} />
        )}

        <p className="caption">
          {hasUnimported && '斜線は、まだ端末から取り込んでいない時間です。'}
          {hasGap && '線が途切れているところは、記録がない時間です（端末の電源が切れていたときなど）。'}
          {hasOutdoorGap && '外の破線が途切れているところは、外の値がない時間です（取得できなかったときなど）。'}
          グラフにカーソルを当てると、その時刻の値が出ます。
        </p>
      </section>
    </>
  );
}

/** 推移の「外との差」（FR-0054）：期間の平均の差・差が最大／最小の区切り・比べた時間 */
function DifferenceStats({
  metric,
  summary,
  bucket,
  nowMs,
}: {
  metric: MetricDefinition;
  summary: DifferenceSummary | null;
  bucket: DifferenceBucket;
  nowMs: number;
}) {
  if (!summary) {
    return <p className="muted stats-empty">この期間は、外の値と比べられる時間がありません。</p>;
  }
  const value = (difference: number) => (
    <div className="stat-value">
      {formatSignedNumber(difference, metric.digits)}
      <span className="unit">{metric.unit}</span>
    </div>
  );
  const when = (ts: string) => formatBucketTime(Date.parse(ts), bucket, nowMs);
  return (
    <div className="stats stats--difference" role="group" aria-label="外との差">
      <div className="stat">
        <div className="stat-label">外との差（平均）</div>
        {value(summary.average)}
        <div className="stat-sub">室内 − 外</div>
      </div>
      <div className="stat">
        <div className="stat-label">差が最大</div>
        {value(summary.maximum.value)}
        <div className="stat-sub">{when(summary.maximum.ts)}</div>
      </div>
      <div className="stat">
        <div className="stat-label">差が最小</div>
        {value(summary.minimum.value)}
        <div className="stat-sub">{when(summary.minimum.ts)}</div>
      </div>
      <div className="stat">
        <div className="stat-label">比べた時間</div>
        <div className="stat-value">
          {bucket === '1h' ? formatDuration(summary.minutes) : `${formatNumber(summary.buckets)}日`}
        </div>
        <div className="stat-sub">{DIFFERENCE_BASIS_LABELS[bucket]}</div>
      </div>
    </div>
  );
}
