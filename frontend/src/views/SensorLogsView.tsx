import { PageHeader } from '../components/PageHeader';
import { ScrollTable } from '../components/ScrollTable';
import { useImportHistory } from '../hooks/useImportHistory';
import { formatNumber } from '../lib/format';
import type { ImportHistory } from '../lib/importHistory';
import { SENSOR_LOG_COLUMNS } from './settings/sensorLogColumns';
import { SensorLogRow } from './settings/SensorLogTable';

/** センサ情報取得ログ（DSN-0091）：端末から記録を取り込んだ、すべての履歴。設定の画面から開く */
export function SensorLogsView() {
  const { history, loadMore } = useImportHistory();
  return (
    <div className="fill-page">
      <PageHeader eyebrow="設定" title="センサ情報取得ログ">
        <a className="btn btn-secondary" href="#settings">
          設定に戻る
        </a>
      </PageHeader>
      <SensorLogsContent history={history} loadMore={loadMore} />
    </div>
  );
}

interface SensorLogsContentProps {
  history: ImportHistory;
  loadMore: () => void;
}

/** 表の終わりが近づくたびに、続きを読む */
export function SensorLogsContent({ history: { logs, status }, loadMore }: SensorLogsContentProps) {
  const count = formatNumber(logs.length);
  return (
    <section className="card">
      {logs.length > 0 && (
        <ScrollTable
          labelledBy="page-title"
          columns={SENSOR_LOG_COLUMNS}
          rows={logs}
          renderRow={(log, rowIndex) => <SensorLogRow key={log.ts} log={log} rowIndex={rowIndex} />}
          onNearEnd={status === 'ready' ? loadMore : undefined}
        />
      )}
      <p className="log-status" role="status">
        {status === 'loading' && '読み込み中…'}
        {status === 'ready' && `${count}件まで表示。スクロールすると続きを表示します`}
        {status === 'complete' && (logs.length > 0 ? `全${count}件` : 'まだログがありません')}
        {status === 'failed' && (
          <>
            ログを読み込めませんでした。
            <button type="button" className="link" onClick={loadMore}>
              もう一度読み込む
            </button>
          </>
        )}
      </p>
    </section>
  );
}
