import { useState, type CSSProperties } from 'react';
import { useApp } from '../../app/context';
import { FaceIcon } from '../../components/Icon';
import { SelectMenu } from '../../components/SelectMenu';
import { Skeleton } from '../../components/Skeleton';
import { useConditionCounts } from '../../hooks/useConditionCounts';
import { CONDITION_COLOR_VARS, CONDITION_LABELS, CONDITION_LEVELS, recordedDays } from '../../lib/conditions';
import { formatNumber } from '../../lib/format';
import { RECENT_PERIOD_OPTIONS, recentPeriodLabel, type RecentPeriod } from '../../lib/recentPeriod';

/** 体調の日数（良い・普通・悪い）。期間はプルダウンで選ぶ（既定は7日） */
export function ConditionCountsCard() {
  const { dataVersion } = useApp();
  const [period, setPeriod] = useState<RecentPeriod>('7d');
  const { data, error } = useConditionCounts(period, dataVersion);

  return (
    <section className="card">
      <h2 className="card-title period-title">
        <SelectMenu
          label="体調の日数を数える期間"
          options={RECENT_PERIOD_OPTIONS}
          value={period}
          onChange={setPeriod}
        />
        の体調の日数
      </h2>
      {data ? (
        <>
          <div className="count-grid">
            {CONDITION_LEVELS.map((level) => (
              <div
                key={level}
                className="count"
                style={{ '--cond': `var(${CONDITION_COLOR_VARS[level]})` } as CSSProperties}
              >
                <div className="count-label">
                  <FaceIcon level={level} />
                  {CONDITION_LABELS[level]}
                </div>
                <div className="big">
                  {formatNumber(data.counts[level])}
                  <span className="unit">日</span>
                </div>
              </div>
            ))}
          </div>
          <p className="foot">
            {recentPeriodLabel(data.period)}（{formatNumber(data.range.days)}日）のうち、記録は
            {formatNumber(recordedDays(data.counts))}日
          </p>
        </>
      ) : error ? (
        <p className="muted">体調の記録を取得できません（{error.message}）</p>
      ) : (
        <Skeleton height={96} />
      )}
    </section>
  );
}
