/** センサ情報取得ログ（DSN-0091）を、下まで見た分だけ少しずつ読むための状態 */
import type { DeviceImportLog } from '../api/types';

/** 1回に読む件数。問い合わせの回数を減らすため、バックエンドの上限（100）にする */
export const IMPORT_PAGE_SIZE = 100;

export interface ImportHistory {
  /** 読み終わった分（新しい順） */
  logs: readonly DeviceImportLog[];
  /** loading：読み込み中 / ready：続きがある / complete：全部読んだ / failed：続きを読めなかった */
  status: 'loading' | 'ready' | 'complete' | 'failed';
}

export const EMPTY_HISTORY: ImportHistory = { logs: [], status: 'loading' };

/** 続きを読む位置（最後の行の時刻）。まだ1件もなければ undefined（先頭から） */
export function nextCursor(history: ImportHistory): string | undefined {
  return history.logs.at(-1)?.ts;
}

export function startLoading(history: ImportHistory): ImportHistory {
  return { ...history, status: 'loading' };
}

/** 読めた1ページを加える。先頭から読んだ（before がない）なら、前の分を置き換える */
export function addPage(
  history: ImportHistory,
  page: readonly DeviceImportLog[],
  before: string | undefined,
): ImportHistory {
  return {
    logs: before === undefined ? page : [...history.logs, ...page],
    status: page.length < IMPORT_PAGE_SIZE ? 'complete' : 'ready',
  };
}

export function failLoading(history: ImportHistory): ImportHistory {
  return { ...history, status: 'failed' };
}
