import { useRef } from 'react';
import { Icon } from '../../components/Icon';
import { formatIsoMonth, isoMonthOf, isSelectableDate, OLDEST_DATE } from '../../lib/calendar';

interface MonthNavProps {
  /** 表示している月（YYYY-MM） */
  month: string;
  today: string;
  /** 月を months か月動かす */
  onMove: (months: number) => void;
  /** 年月日を選んだ */
  onPick: (date: string) => void;
}

/** カレンダーの月の切り替え：前の月・年月日を選ぶボタン・次の月 */
export function MonthNav({ month, today, onMove, onPick }: MonthNavProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const label = formatIsoMonth(month);

  const openPicker = () => {
    const input = inputRef.current;
    if (!input) return;
    input.value = ''; // 前と同じ日を選んでも、選んだことが分かるようにする
    input.showPicker();
  };

  return (
    <div className="cal-nav" role="group" aria-label="表示する月">
      <button
        type="button"
        className="cal-nav-btn"
        disabled={month <= isoMonthOf(OLDEST_DATE)}
        onClick={() => onMove(-1)}
      >
        <Icon name="chevron" className="is-back" />
        前の月
      </button>
      <span className="cal-pick">
        <button
          type="button"
          className="cal-pick-btn"
          title="年月日を選ぶ"
          aria-label={`${label}を表示中。年月日を選んで表示する`}
          aria-haspopup="dialog"
          onClick={openPicker}
        >
          <Icon name="calendar" />
          {label}
        </button>
        {/* 選ぶ画面はブラウザのものを使う。欄は見せず、上のボタンから開く */}
        <input
          ref={inputRef}
          type="date"
          tabIndex={-1}
          aria-hidden="true"
          min={OLDEST_DATE}
          max={today}
          onChange={(event) => {
            if (isSelectableDate(event.target.value, today)) onPick(event.target.value);
          }}
        />
      </span>
      <button type="button" className="cal-nav-btn" disabled={month >= isoMonthOf(today)} onClick={() => onMove(1)}>
        次の月
        <Icon name="chevron" />
      </button>
    </div>
  );
}
