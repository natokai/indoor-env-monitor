import { api } from '../../api/client';
import type { DeviceImportLog } from '../../api/types';
import { useApp } from '../../app/context';
import { POLL_INTERVAL_MS } from '../../config';
import { usePolling } from '../../hooks/usePolling';
import { SensorLogTable } from './SensorLogTable';

/** 設定の画面に出す件数。すべてのログは「センサ情報取得ログ」の画面で見る */
const RECENT_LOGS = 5;
const TITLE_ID = 'setting-sensor-log';

const fetchRecentLogs = (signal: AbortSignal) => api.listDeviceImports({ limit: RECENT_LOGS }, signal);

/** センサ情報取得ログ（FR-0026）の直近の分 */
export function SensorLogSection() {
  const { dataVersion } = useApp();
  const { data, error } = usePolling(fetchRecentLogs, POLL_INTERVAL_MS, dataVersion);
  return (
    <section className="card setting" aria-labelledby={TITLE_ID}>
      <h2 id={TITLE_ID}>センサ情報取得ログ</h2>
      {data ? (
        <RecentSensorLogs logs={data} />
      ) : (
        <p className="log-status" role="status">
          {error ? `ログを読み込めませんでした（${error.message}）` : '読み込み中…'}
        </p>
      )}
    </section>
  );
}

export function RecentSensorLogs({ logs }: { logs: readonly DeviceImportLog[] }) {
  if (logs.length === 0) return <p className="log-status">まだログがありません</p>;
  return (
    <>
      <SensorLogTable logs={logs} labelledBy={TITLE_ID} />
      {logs.length === RECENT_LOGS && (
        <p className="foot">
          <a className="link" href="#sensor-logs">
            全て表示 ›
          </a>
        </p>
      )}
    </>
  );
}
