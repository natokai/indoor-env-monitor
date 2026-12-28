import { useMemo } from 'react';
import type { ComfortRanges, IndoorReading } from '../../api/types';
import { Icon } from '../../components/Icon';
import { judgePeriod, type PeriodVerdict } from '../../lib/insight';
import { METRIC_ORDER, METRICS } from '../../lib/metrics';

const VERDICT_TEXTS: Readonly<Record<PeriodVerdict, string>> = {
  within: '基準値内',
  outside: '基準値を外れた時間あり',
  none: '記録なし',
};

interface InsightCardProps {
  /** 過去24時間の生データ（読み込み中は undefined） */
  readings: readonly IndoorReading[] | undefined;
  ranges: ComfortRanges;
  onOpen: () => void;
}

/** 概要の「気づき」。過去24時間が基準値に収まっていたかを出す。押すと振り返りを開く（FR-0049） */
export function InsightCard({ readings, ranges, onOpen }: InsightCardProps) {
  const results = useMemo(() => {
    if (!readings) return null;
    const verdicts = judgePeriod(readings, ranges);
    return METRIC_ORDER.map((key) => ({ key, label: METRICS[key].label, verdict: verdicts[key] }));
  }, [readings, ranges]);
  const description = results
    ? `過去24時間の${results.map(({ label, verdict }) => `${label}は${VERDICT_TEXTS[verdict]}`).join('、')}`
    : '読み込み中';

  return (
    <button type="button" className="card tile" onClick={onOpen} aria-label={`気づき。${description}。振り返りを見る`}>
      <span className="card-title">
        気づき
        <span className="sub">
          過去24時間
          <Icon name="chevron" />
        </span>
      </span>
      {results ? (
        results.map(({ key, label, verdict }) => (
          <span key={key} className="insight-row">
            <span>{label}</span>
            <span className={verdict === 'outside' ? 'is-warn' : undefined}>{VERDICT_TEXTS[verdict]}</span>
          </span>
        ))
      ) : (
        <span className="muted">読み込み中…</span>
      )}
    </button>
  );
}
