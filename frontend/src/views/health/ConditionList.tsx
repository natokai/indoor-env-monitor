import type { DailyCondition } from '../../api/types';
import { FaceIcon, Icon } from '../../components/Icon';
import { CONDITION_COLOR_VARS, CONDITION_LABELS } from '../../lib/conditions';
import { formatIsoDate } from '../../lib/datetime';
import { formatNumber } from '../../lib/format';

interface ConditionListProps {
  /** 並べる日（YYYY-MM-DD） */
  dates: readonly string[];
  /** 日付ごとの記録 */
  byDate: ReadonlyMap<string, DailyCondition>;
  /** 選んでいる日 */
  selectedDate: string;
  onSelect: (date: string) => void;
}

/** 日ごとの体調の一覧（DSN-0085）。記録のない日も出す */
export function ConditionList({ dates, byDate, selectedDate, onSelect }: ConditionListProps) {
  return (
    <ul className="list">
      {dates.map((date) => (
        <ConditionRow
          key={date}
          label={formatIsoDate(date)}
          record={byDate.get(date) ?? null}
          selected={date === selectedDate}
          onSelect={() => onSelect(date)}
        />
      ))}
    </ul>
  );
}

interface ConditionRowProps {
  label: string;
  record: DailyCondition | null;
  selected: boolean;
  onSelect: () => void;
}

function ConditionRow({ label, record, selected, onSelect }: ConditionRowProps) {
  return (
    <li>
      <button type="button" className="list-btn" aria-current={selected ? 'date' : undefined} onClick={onSelect}>
        {record ? (
          <span className="li-icon" style={{ color: `var(${CONDITION_COLOR_VARS[record.condition]})` }}>
            <FaceIcon level={record.condition} />
          </span>
        ) : (
          <span className="li-icon li-icon--empty">
            <Icon name="empty" />
          </span>
        )}
        <span className="li-main">
          <span className={`li-title${record ? '' : ' muted'}`}>
            {label}
            {record && <span className="li-cond">{CONDITION_LABELS[record.condition]}</span>}
          </span>
          <span className="li-sub">{record ? record.memo : '記録なし'}</span>
        </span>
        {record && (
          <span className="li-side">
            {record.body_temp_c != null && `${formatNumber(record.body_temp_c, 1)}℃`}
            <br />
            {record.sleep_hours != null && `睡眠 ${formatNumber(record.sleep_hours, 1)}時間`}
          </span>
        )}
      </button>
    </li>
  );
}
