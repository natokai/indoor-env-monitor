import type { DeviceImportLog } from '../../api/types';
import { formatDateTime } from '../../lib/datetime';
import { SENSOR_LOG_COLUMNS } from './sensorLogColumns';

interface SensorLogTableProps {
  logs: readonly DeviceImportLog[];
  /** 表の名前にする見出しの id */
  labelledBy: string;
}

/** 端末から記録を取り込んだ日時と結果の、短い表（FR-0026） */
export function SensorLogTable({ logs, labelledBy }: SensorLogTableProps) {
  return (
    <table className="data-table" aria-labelledby={labelledBy}>
      <thead>
        <tr>
          {SENSOR_LOG_COLUMNS.map(({ label }) => (
            <th key={label} scope="col">
              {label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {logs.map((log) => (
          <SensorLogRow key={log.ts} log={log} />
        ))}
      </tbody>
    </table>
  );
}

interface SensorLogRowProps {
  log: DeviceImportLog;
  /** 一部の行だけを描く表での、行の番号 */
  rowIndex?: number;
}

export function SensorLogRow({ log, rowIndex }: SensorLogRowProps) {
  return (
    <tr aria-rowindex={rowIndex}>
      <td>{formatDateTime(Date.parse(log.ts))}</td>
      {log.result === 'ok' ? (
        <td>取得完了{log.records_lost && '（古い記録の一部は、取得する前に消えていました）'}</td>
      ) : (
        <td className="is-failed">取得失敗</td>
      )}
    </tr>
  );
}
