import { useMemo } from 'react';
import type { DailyCondition } from '../api/types';
import { useApp } from '../app/context';
import { PageHeader } from '../components/PageHeader';
import { ViewSkeleton } from '../components/Skeleton';
import { useAllConditions } from '../hooks/useConditionHistory';
import { allDates } from '../lib/conditionHistory';
import { formatNumber } from '../lib/format';
import { ConditionHistoryError } from './health/ConditionHistoryError';
import { ConditionTable } from './health/ConditionTable';

const TITLE_ID = 'all-records-title';

/** 体調の記録（DSN-0086）：すべての記録。行を押すと、体調の画面でその日を直せる */
export function HealthRecordsView() {
  const { dataVersion } = useApp();
  const { data, error } = useAllConditions(dataVersion);
  return (
    <div className="fill-page">
      <PageHeader eyebrow="体調" title="体調の記録">
        <a className="btn btn-secondary" href="#health">
          体調に戻る
        </a>
      </PageHeader>
      {error && <ConditionHistoryError error={error} hasData={data != null} />}
      {data ? <AllRecords today={data.today} records={data.records} /> : <ViewSkeleton rows={[[420]]} />}
    </div>
  );
}

interface AllRecordsProps {
  today: string;
  /** すべての記録（古い順） */
  records: readonly DailyCondition[];
}

export function AllRecords({ today, records }: AllRecordsProps) {
  const { openCondition } = useApp();
  const oldest = records[0]?.date ?? null;
  const dates = useMemo(() => allDates(today, oldest), [today, oldest]);
  return (
    <section className="card">
      <h2 className="card-title" id={TITLE_ID}>
        すべての記録
        {dates.length > 0 && <span className="sub">全{formatNumber(dates.length)}日分。押すとその日を直せます</span>}
      </h2>
      {dates.length > 0 ? (
        <ConditionTable
          labelledBy={TITLE_ID}
          dates={dates}
          records={records}
          onSelect={(date) => openCondition(date === today ? null : date)}
        />
      ) : (
        <p className="muted">まだ記録がありません</p>
      )}
    </section>
  );
}
