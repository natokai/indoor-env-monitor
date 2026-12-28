import { Fragment, useEffect, type CSSProperties } from 'react';
import type { DailyCondition, IndoorReading } from '../../api/types';
import { FaceIcon, Icon } from '../../components/Icon';
import { CONDITION_COLOR_VARS, CONDITION_LABELS } from '../../lib/conditions';
import { formatIsoDateLong, formatIsoDateNear } from '../../lib/datetime';
import { formatNumber } from '../../lib/format';
import { METRIC_ORDER, METRICS } from '../../lib/metrics';

const TITLE_ID = 'day-panel-title';

interface DayDetailPanelProps {
  date: string;
  today: string;
  condition: DailyCondition | undefined;
  /** その日の室内の1日平均 */
  daily: IndoorReading | undefined;
  onClose: () => void;
}

/**
 * 日の詳細（見るだけ）。モーダルにしないので、開いている間もほかの操作ができる。
 * Esc・× ボタンで閉じる。振り返りの画面の中に置くので、ほかの画面に移ると閉じる
 */
export function DayDetailPanel({ date, today, condition, daily, onClose }: DayDetailPanelProps) {
  const isToday = date === today;
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  return (
    <aside className="day-panel" aria-labelledby={TITLE_ID}>
      <header className="day-panel-head">
        <h2 id={TITLE_ID}>
          {isToday ? '今日' : formatIsoDateNear(date, today)}
          <span className="sub">{formatIsoDateLong(date)}</span>
        </h2>
        <button type="button" className="icon-btn" aria-label="詳細を閉じる" onClick={onClose}>
          <Icon name="close" />
        </button>
      </header>

      <section className="day-section">
        <h3>体調</h3>
        {condition ? (
          <>
            <div
              className="day-cond"
              style={{ '--cond': `var(${CONDITION_COLOR_VARS[condition.condition]})` } as CSSProperties}
            >
              <FaceIcon level={condition.condition} />
              {CONDITION_LABELS[condition.condition]}
            </div>
            <dl className="day-facts">
              <dt>体温</dt>
              <dd>{condition.body_temp_c == null ? '—' : `${formatNumber(condition.body_temp_c, 1)}℃`}</dd>
              <dt>睡眠</dt>
              <dd>{condition.sleep_hours == null ? '—' : `${formatNumber(condition.sleep_hours, 1)}時間`}</dd>
              <dt>メモ</dt>
              <dd>{condition.memo ?? '—'}</dd>
            </dl>
          </>
        ) : (
          <p className="muted">記録なし</p>
        )}
      </section>

      <section className="day-section">
        <h3>室内の平均{isToday ? '（今日のここまで）' : ''}</h3>
        {daily ? (
          <dl className="day-facts">
            {METRIC_ORDER.map((key) => {
              const metric = METRICS[key];
              const value = metric.indoor(daily);
              return (
                <Fragment key={key}>
                  <dt>{metric.label}</dt>
                  <dd>{value == null ? '—' : `${formatNumber(value, metric.digits)}${metric.unit}`}</dd>
                </Fragment>
              );
            })}
          </dl>
        ) : (
          <p className="muted">記録なし</p>
        )}
      </section>
    </aside>
  );
}
