import { useState } from 'react';
import { useApp } from '../../app/context';
import { SelectMenu } from '../../components/SelectMenu';
import { Skeleton } from '../../components/Skeleton';
import { useConditionCounts } from '../../hooks/useConditionCounts';
import {
  CONDITION_COLOR_VARS,
  CONDITION_LABELS,
  CONDITION_LEVELS,
  recordedDays,
  type ConditionCounts,
} from '../../lib/conditions';
import { formatNumber } from '../../lib/format';
import { RECENT_PERIOD_OPTIONS, type RecentPeriod } from '../../lib/recentPeriod';

/** 体調ごとの日数の割合（FR-0039）。期間はプルダウンで選ぶ */
export function ConditionBreakdownCard() {
  const { dataVersion } = useApp();
  const [period, setPeriod] = useState<RecentPeriod>('30d');
  const { data, error } = useConditionCounts(period, dataVersion);
  return (
    <section className="card">
      <h2 className="card-title period-title">
        <SelectMenu label="体調の割合の期間" options={RECENT_PERIOD_OPTIONS} value={period} onChange={setPeriod} />
        の体調
        {data && <span className="sub">{formatNumber(recordedDays(data.counts))}日分の記録</span>}
      </h2>
      {data ? (
        <ConditionBreakdown counts={data.counts} />
      ) : error ? (
        <p className="muted">体調の記録を取得できません（{error.message}）</p>
      ) : (
        <Skeleton height={48} />
      )}
    </section>
  );
}

export function ConditionBreakdown({ counts }: { counts: ConditionCounts }) {
  return (
    <>
      <div className="stackbar" aria-hidden="true">
        {CONDITION_LEVELS.map((level) => (
          <span key={level} style={{ flex: counts[level], background: `var(${CONDITION_COLOR_VARS[level]})` }} />
        ))}
      </div>
      <div className="stack-legend">
        {CONDITION_LEVELS.map((level) => (
          <span key={level}>
            <i className="sw sw-dot" style={{ background: `var(${CONDITION_COLOR_VARS[level]})` }} />
            {CONDITION_LABELS[level]} {formatNumber(counts[level])}日
          </span>
        ))}
      </div>
    </>
  );
}
