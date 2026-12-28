import { useCallback, useMemo, useRef, useState } from 'react';
import type { ComfortRanges } from '../api/types';
import { useApp } from '../app/context';
import { PageHeader } from '../components/PageHeader';
import { ViewSkeleton } from '../components/Skeleton';
import { useCalendarMonth, type CalendarData } from '../hooks/useCalendarMonth';
import { HEATMAP_WEEKS, useReviewData, type ReviewData } from '../hooks/useReviewData';
import { buildCalendar, dailyReadingOn, isoMonthOf, moveIsoMonth } from '../lib/calendar';
import { METRIC_ORDER } from '../lib/metrics';
import { toHourlySlots } from '../lib/weekdayHour';
import { ConditionCalendar } from './review/ConditionCalendar';
import { ConditionCountsCard } from './review/ConditionCountsCard';
import { DayDetailPanel } from './review/DayDetailPanel';
import { IndoorStatsCard } from './review/IndoorStatsCard';
import { WeekdayHourHeatmap } from './review/WeekdayHourHeatmap';

/**
 * 振り返り（DSN-0088）：左に室内環境と体調の日数、右に日ごとの体調（押すと日の詳細）、
 * その下に曜日と時刻ごとの温度・湿度・CO2
 */
export function ReviewView() {
  const { dataVersion, snapshot } = useApp();
  const ranges = snapshot.data?.settings.comfort_ranges;
  // 見たい月（null なら今月）。読み終わるまでは、前の月を表示し続ける
  const [month, setMonth] = useState<string | null>(null);
  const review = useReviewData(dataVersion);
  const calendar = useCalendarMonth(month, dataVersion);
  const error = review.error ?? calendar.error;
  const shown = calendar.data;

  return (
    <>
      <PageHeader eyebrow="室内環境と体調" title="振り返り" />
      {error && (
        <p className="banner" role="alert">
          データを取得できません（{error.message}）
        </p>
      )}
      {review.data && shown && ranges ? (
        <ReviewContent
          data={review.data}
          calendar={shown}
          ranges={ranges}
          onMoveMonth={(months) => setMonth((current) => moveIsoMonth(current ?? shown.month, months, shown.today))}
          onShowMonth={setMonth}
        />
      ) : (
        <ViewSkeleton rows={[[430, 430], [240], [240], [240]]} />
      )}
    </>
  );
}

interface ReviewContentProps {
  data: ReviewData;
  calendar: CalendarData;
  ranges: ComfortRanges;
  /** カレンダーの月を months か月動かす */
  onMoveMonth: (months: number) => void;
  onShowMonth: (month: string) => void;
}

export function ReviewContent({ data, calendar, ranges, onMoveMonth, onShowMonth }: ReviewContentProps) {
  // 詳細を開く日。この画面の中に持つので、ほかの画面に移ると閉じる
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const calendarRef = useRef<HTMLDivElement>(null);
  const slots = useMemo(() => toHourlySlots(data.hourly), [data.hourly]);
  const { month, today, conditions, daily } = calendar;
  const cells = useMemo(() => buildCalendar(conditions, month, today), [conditions, month, today]);
  // 選んだ日の月を読み終わるまでは、「記録なし」と出さないように、詳細を開かない
  const openDate = cells.some((cell) => cell.date === selectedDate) ? selectedDate : null;

  const toggleDate = useCallback((date: string) => {
    setSelectedDate((current) => (current === date ? null : date));
  }, []);
  const closePanel = useCallback(() => {
    // パネルの中のボタンが消えるので、押していた日付にフォーカスを戻す
    if (selectedDate != null) {
      calendarRef.current?.querySelector<HTMLButtonElement>(`[data-date="${selectedDate}"]`)?.focus();
    }
    setSelectedDate(null);
  }, [selectedDate]);
  const moveMonth = (months: number) => {
    setSelectedDate(null);
    onMoveMonth(months);
  };
  const pickDate = (date: string) => {
    setSelectedDate(date);
    onShowMonth(isoMonthOf(date));
  };

  return (
    <div className={openDate ? 'review has-panel' : 'review'}>
      <div className="stack">
        <div className="review-top">
          <div className="review-side">
            <IndoorStatsCard />
            <ConditionCountsCard />
          </div>
          <ConditionCalendar
            month={month}
            today={today}
            cells={cells}
            selectedDate={openDate}
            onSelect={toggleDate}
            onMoveMonth={moveMonth}
            onPickDate={pickDate}
            gridRef={calendarRef}
          />
        </div>
        {METRIC_ORDER.map((key) => (
          <WeekdayHourHeatmap
            key={key}
            metricKey={key}
            ranges={ranges}
            slots={slots}
            fromMs={data.heatmapFromMs}
            toMs={data.heatmapToMs}
            weeks={HEATMAP_WEEKS}
          />
        ))}
      </div>
      {openDate && (
        <DayDetailPanel
          date={openDate}
          today={today}
          condition={conditions.find((c) => c.date === openDate)}
          daily={dailyReadingOn(daily, openDate)}
          onClose={closePanel}
        />
      )}
    </div>
  );
}
