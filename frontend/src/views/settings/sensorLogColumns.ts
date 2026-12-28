import type { ScrollTableColumn } from '../../components/ScrollTable';

/** センサ情報取得ログの列（設定の画面と、センサ情報取得ログの画面で使う） */
export const SENSOR_LOG_COLUMNS: readonly ScrollTableColumn[] = [{ label: '日時', width: '200px' }, { label: '結果' }];
