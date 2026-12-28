import { useState, type CSSProperties } from 'react';
import { useApp } from '../app/context';
import { PageHeader } from '../components/PageHeader';
import { ViewSkeleton } from '../components/Skeleton';
import { useConditionHistory, type ConditionHistory } from '../hooks/useConditionHistory';
import { isDateLoaded, recentDates } from '../lib/conditionHistory';
import { isAutoFilled, latestDetailsBefore, NO_DETAILS } from '../lib/conditions';
import { ConditionBreakdownCard } from './health/ConditionBreakdown';
import { ConditionEditor } from './health/ConditionEditor';
import { ConditionHistoryError } from './health/ConditionHistoryError';
import { ConditionList } from './health/ConditionList';

/** 一覧でスクロールせずに見える日数 */
const VISIBLE_DAYS = 10;

/** 体調（DSN-0085）：左に1日分の入力、右にこれまでの記録 */
export function HealthView() {
  const { dataVersion, conditionDate } = useApp();
  const { data, error } = useConditionHistory(conditionDate, dataVersion);
  return (
    <>
      <PageHeader eyebrow="毎日の記録" title="体調" />
      {error && <ConditionHistoryError error={error} hasData={data != null} />}
      {data ? <HealthContent history={data} /> : <HealthSkeleton />}
    </>
  );
}

function HealthSkeleton() {
  return <ViewSkeleton rows={[[760, 760]]} />;
}

export function HealthContent({ history }: { history: ConditionHistory }) {
  const { snapshot, conditionDate, openCondition } = useApp();
  const [memoHeight, setMemoHeight] = useState('');
  const { today, byDate } = history;
  const date = conditionDate ?? today;
  if (!isDateLoaded(history, date)) return <HealthSkeleton />;
  const record = byDate.get(date) ?? null;
  const autoFilled = isAutoFilled(date, snapshot.data?.settings.condition_auto_fill_since ?? null);

  return (
    <div className="health">
      <ConditionEditor
        // 日付を変えたとき・保存して記録が変わったときに、入力欄を記録の値に戻す
        key={`${date}|${record?.updated_at ?? ''}|${autoFilled}`}
        date={date}
        today={today}
        record={record}
        latestBefore={autoFilled ? latestDetailsBefore(byDate.values(), date) : NO_DETAILS}
        onBackToToday={() => openCondition(null)}
        memoHeight={memoHeight}
        onMemoResize={setMemoHeight}
      />
      <div className="health-side">
        <ConditionBreakdownCard />
        <section className="card">
          <h2 className="card-title">
            これまでの記録<span className="sub">押すとその日を直せます</span>
          </h2>
          <div className="list-window" style={{ '--visible-rows': VISIBLE_DAYS } as CSSProperties}>
            <ConditionList
              dates={recentDates(today)}
              byDate={byDate}
              selectedDate={date}
              onSelect={(day) => openCondition(day === today ? null : day)}
            />
          </div>
          <p className="foot">
            <a className="link" href="#health-records">
              全て表示 ›
            </a>
          </p>
        </section>
      </div>
    </div>
  );
}
