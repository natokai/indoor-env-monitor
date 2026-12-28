import type { CSSProperties, Ref } from 'react';
import { FaceIcon } from '../../components/Icon';
import { WEEKDAYS_MON, type CalendarCell } from '../../lib/calendar';
import { CONDITION_COLOR_VARS, CONDITION_LABELS, CONDITION_LEVELS } from '../../lib/conditions';
import { formatIsoDateNear } from '../../lib/datetime';
import { MonthNav } from './MonthNav';

interface ConditionCalendarProps {
  /** 表示している月（YYYY-MM） */
  month: string;
  today: string;
  cells: readonly CalendarCell[];
  selectedDate: string | null;
  onSelect: (date: string) => void;
  onMoveMonth: (months: number) => void;
  onPickDate: (date: string) => void;
  /** 日付のボタンを入れる枠（パネルを閉じたときに、押していた日へフォーカスを戻すため） */
  gridRef: Ref<HTMLDivElement>;
}

/** 日ごとの体調（1か月のカレンダー）。日付を押すとその日の詳細を開く */
export function ConditionCalendar({
  month,
  today,
  cells,
  selectedDate,
  onSelect,
  onMoveMonth,
  onPickDate,
  gridRef,
}: ConditionCalendarProps) {
  return (
    <section className="card calendar">
      <div className="cal-head">
        <h2 className="card-title">日ごとの体調</h2>
        <MonthNav month={month} today={today} onMove={onMoveMonth} onPick={onPickDate} />
      </div>
      <div className="cal" ref={gridRef}>
        {WEEKDAYS_MON.map((label) => (
          <div key={label} className="cal-h" aria-hidden="true">
            {label}
          </div>
        ))}
        {cells.map((cell) => (
          <CalendarDay
            key={cell.date}
            cell={cell}
            today={today}
            selected={cell.date === selectedDate}
            onSelect={onSelect}
          />
        ))}
      </div>
      <div className="stack-legend cal-legend">
        {CONDITION_LEVELS.map((level) => (
          <span key={level}>
            <i className="sw sw-dot" style={{ background: `var(${CONDITION_COLOR_VARS[level]})` }} />
            {CONDITION_LABELS[level]}
          </span>
        ))}
        <span>
          <i className="sw sw-dot sw-empty" />
          記録なし
        </span>
        <span className="cal-hint">日付を押すとその日の詳細</span>
      </div>
    </section>
  );
}

interface CalendarDayProps {
  cell: CalendarCell;
  today: string;
  selected: boolean;
  onSelect: (date: string) => void;
}

function CalendarDay({ cell, today, selected, onSelect }: CalendarDayProps) {
  const { date, label, condition, isToday, isFuture, isOutside } = cell;
  if (isFuture) {
    return (
      <div className="cal-d empty" aria-hidden="true">
        {label}
      </div>
    );
  }
  const classes = [
    'cal-d',
    condition && 'has-condition',
    isToday && 'today',
    isOutside && 'is-outside',
  ].filter(Boolean);
  return (
    <button
      type="button"
      data-date={date}
      className={classes.join(' ')}
      style={condition ? ({ '--cond': `var(${CONDITION_COLOR_VARS[condition]})` } as CSSProperties) : undefined}
      aria-pressed={selected}
      aria-label={`${formatIsoDateNear(date, today)}：${condition ? `体調 ${CONDITION_LABELS[condition]}` : '記録なし'}`}
      onClick={() => onSelect(date)}
    >
      {label}
      {condition && <FaceIcon level={condition} className="cal-face" />}
    </button>
  );
}
