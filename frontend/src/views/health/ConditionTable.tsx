import { useMemo } from 'react';
import type { DailyCondition } from '../../api/types';
import { FaceIcon } from '../../components/Icon';
import { ScrollTable, type ScrollTableColumn } from '../../components/ScrollTable';
import { CONDITION_COLOR_VARS, CONDITION_LABELS } from '../../lib/conditions';
import { formatIsoDate } from '../../lib/datetime';
import { formatNumber } from '../../lib/format';

const COLUMNS: readonly ScrollTableColumn[] = [
  { label: '日付', width: '130px' },
  { label: '体調', width: '120px' },
  { label: '体温', width: '100px' },
  { label: '睡眠', width: '100px' },
  { label: 'メモ' },
];

interface ConditionTableProps {
  labelledBy: string;
  /** 並べる日（YYYY-MM-DD） */
  dates: readonly string[];
  records: readonly DailyCondition[];
  onSelect: (date: string) => void;
}

/** 日ごとの体調の表（DSN-0086）。記録のない日も出す。行のどこを押しても、その日を選べる */
export function ConditionTable({ labelledBy, dates, records, onSelect }: ConditionTableProps) {
  const byDate = useMemo(() => new Map(records.map((row) => [row.date, row])), [records]);
  return (
    <ScrollTable
      labelledBy={labelledBy}
      columns={COLUMNS}
      rows={dates}
      renderRow={(date, rowIndex) => (
        <ConditionTableRow
          key={date}
          date={date}
          record={byDate.get(date) ?? null}
          rowIndex={rowIndex}
          onSelect={onSelect}
        />
      )}
    />
  );
}

interface ConditionTableRowProps {
  date: string;
  record: DailyCondition | null;
  rowIndex: number;
  onSelect: (date: string) => void;
}

function ConditionTableRow({ date, record, rowIndex, onSelect }: ConditionTableRowProps) {
  return (
    <tr className="is-clickable" aria-rowindex={rowIndex}>
      <td>
        <button type="button" className="row-btn" onClick={() => onSelect(date)}>
          {formatIsoDate(date)}
        </button>
      </td>
      <td>
        {record ? (
          <span className="cell-condition">
            <span className="cell-face" style={{ color: `var(${CONDITION_COLOR_VARS[record.condition]})` }}>
              <FaceIcon level={record.condition} />
            </span>
            {CONDITION_LABELS[record.condition]}
          </span>
        ) : (
          <span className="muted">記録なし</span>
        )}
      </td>
      <td>{record?.body_temp_c != null && `${formatNumber(record.body_temp_c, 1)}℃`}</td>
      <td>{record?.sleep_hours != null && `${formatNumber(record.sleep_hours, 1)}時間`}</td>
      <td>{record?.memo}</td>
    </tr>
  );
}
