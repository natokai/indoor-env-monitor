import { useState } from 'react';
import type { MetricSummary } from '../../api/types';
import { useApp } from '../../app/context';
import { SelectMenu } from '../../components/SelectMenu';
import { useIndoorStats } from '../../hooks/useIndoorStats';
import { formatRecordTime } from '../../lib/datetime';
import { formatNumber } from '../../lib/format';
import { METRIC_CHANGES, metricChange, STATISTIC_OPTIONS, statisticOf, type Statistic } from '../../lib/indoorStats';
import { METRIC_ORDER, METRICS, type MetricKey } from '../../lib/metrics';
import { previousPeriodLabel, RECENT_PERIOD_OPTIONS, type RecentPeriod } from '../../lib/recentPeriod';

/** 室内環境（温度・湿度・CO2）。期間と、項目ごとの平均・最大・最小をプルダウンで選ぶ */
export function IndoorStatsCard() {
  const { dataVersion } = useApp();
  const [period, setPeriod] = useState<RecentPeriod>('7d');
  const [statistics, setStatistics] = useState<Readonly<Record<MetricKey, Statistic>>>({
    temperature: 'average',
    humidity: 'average',
    co2: 'average',
  });
  const { data, error } = useIndoorStats(period, dataVersion);

  return (
    <section className="card indoor-stats">
      <h2 className="card-title period-title">
        <SelectMenu label="室内環境の期間" options={RECENT_PERIOD_OPTIONS} value={period} onChange={setPeriod} />
        の室内環境
      </h2>
      {!data && error ? (
        <p className="muted">室内の記録を取得できません（{error.message}）</p>
      ) : (
        <div className="indoor-stat-rows" aria-busy={!data}>
          {METRIC_ORDER.map((key) => (
            <IndoorStatsRow
              key={key}
              metricKey={key}
              statistic={statistics[key]}
              onStatisticChange={(next) => setStatistics((previous) => ({ ...previous, [key]: next }))}
              period={period}
              values={
                data && {
                  current: METRICS[key].summary(data.current),
                  previous: METRICS[key].summary(data.previous),
                  nowMs: data.nowMs,
                }
              }
            />
          ))}
        </div>
      )}
    </section>
  );
}

interface IndoorStatsRowProps {
  metricKey: MetricKey;
  statistic: Statistic;
  onStatisticChange: (statistic: Statistic) => void;
  period: RecentPeriod;
  /** 選んだ期間と、その前の期間の数値（読み込み中は undefined） */
  values: { current: MetricSummary | null; previous: MetricSummary | null; nowMs: number } | undefined;
}

export function IndoorStatsRow({ metricKey, statistic, onStatisticChange, period, values }: IndoorStatsRowProps) {
  const metric = METRICS[metricKey];
  const current = values && statisticOf(values.current, statistic);
  return (
    <div className="indoor-stat" role="group" aria-label={metric.label}>
      <SelectMenu
        label={`${metric.label}の集計`}
        options={STATISTIC_OPTIONS}
        value={statistic}
        onChange={onStatisticChange}
      />
      <span className="metric-name">
        <i className="metric-dot" style={{ background: `var(${metric.colorVar})` }} />
        <span className="indoor-stat-name">{metric.label}</span>
      </span>
      {values && (
        <>
          <span className="big">
            {formatNumber(current?.value, metric.digits)}
            <span className="unit">{metric.unit}</span>
          </span>
          <span className="indoor-stat-note">
            <Delta
              metricKey={metricKey}
              current={current?.value ?? null}
              previous={statisticOf(values.previous, statistic)?.value ?? null}
              previousLabel={previousPeriodLabel(period)}
            />
            {current?.ts && (
              <span className="indoor-stat-time">{formatRecordTime(Date.parse(current.ts), values.nowMs)}</span>
            )}
          </span>
        </>
      )}
    </div>
  );
}

interface DeltaProps {
  metricKey: MetricKey;
  current: number | null;
  previous: number | null;
  previousLabel: string;
}

/** 前の期間との差。良し悪しを言える項目（CO2）だけに色を付ける */
function Delta({ metricKey, current, previous, previousLabel }: DeltaProps) {
  const { digits, unit } = METRICS[metricKey];
  const change = METRIC_CHANGES[metricKey];
  const isPercent = change.kind === 'percent';
  const value = metricChange(current, previous, change, digits);
  if (previous == null) return <span className="delta muted">{previousLabel}の記録はありません</span>;
  if (value == null) return null;
  if (value === 0) return <span className="delta muted">{previousLabel}と同じ</span>;
  const tone = isPercent ? (value < 0 === change.lowerIsBetter ? ' is-good' : ' is-warn') : '';
  return (
    <span className={`delta${tone}`}>
      {value < 0 ? '↓' : '↑'} {formatNumber(Math.abs(value), isPercent ? 0 : digits)}
      {isPercent ? '%' : unit} <span>{previousLabel}より</span>
    </span>
  );
}
