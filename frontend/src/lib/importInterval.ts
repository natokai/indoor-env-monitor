/** 端末から自動で取り込む間隔（FR-0067） */
import { STALE_AFTER_MS } from '../config';
import { MINUTE_MS } from './datetime';

/** 選べる間隔[分]。バックエンドの models.py の IMPORT_INTERVAL_RANGE_MIN と同じ範囲にする */
const MIN_INTERVAL = 1;
const MAX_INTERVAL = 60;

export const IMPORT_INTERVAL_OPTIONS: readonly number[] = Array.from(
  { length: MAX_INTERVAL - MIN_INTERVAL + 1 },
  (_, i) => MIN_INTERVAL + i,
);

/** 取り込みにかかる時間と、画面に出るまでの遅れの見込み */
const ARRIVAL_MARGIN_MS = 5 * MINUTE_MS;

/** 最後の記録がこれより古ければ、古いとみなす。間隔が長いときは、次の取り込みが届くまで待つ */
export function staleAfterMs(intervalMin: number): number {
  return Math.max(STALE_AFTER_MS, intervalMin * MINUTE_MS + ARRIVAL_MARGIN_MS);
}
