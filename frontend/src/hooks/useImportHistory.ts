import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import {
  addPage,
  EMPTY_HISTORY,
  failLoading,
  IMPORT_PAGE_SIZE,
  nextCursor,
  startLoading,
  type ImportHistory,
} from '../lib/importHistory';

/** before より前の1ページを読み、履歴をどう変えるかを返す */
async function readPage(
  before: string | undefined,
  signal: AbortSignal,
): Promise<(history: ImportHistory) => ImportHistory> {
  try {
    const page = await api.listDeviceImports({ limit: IMPORT_PAGE_SIZE, before }, signal);
    return (history) => addPage(history, page, before);
  } catch {
    return failLoading;
  }
}

/**
 * センサ情報取得ログ（DSN-0091）。開いたときに最初の1ページだけを読み、続きは loadMore で読む。
 * 読んでいる途中で行がずれないように、開いている間は取り直さない。
 */
export function useImportHistory() {
  const [history, setHistory] = useState<ImportHistory>(EMPTY_HISTORY);
  /** 読み込み中の要求（なければ null） */
  const request = useRef<AbortController | null>(null);

  const load = useCallback((before?: string) => {
    request.current?.abort();
    const current = new AbortController();
    request.current = current;
    void readPage(before, current.signal).then((update) => {
      if (current.signal.aborted) return;
      request.current = null;
      setHistory(update);
    });
  }, []);

  useEffect(() => {
    load();
    return () => request.current?.abort();
  }, [load]);

  const loadMore = useCallback(() => {
    if (request.current) return; // 同じ続きを二重に読まない
    setHistory(startLoading);
    load(nextCursor(history));
  }, [load, history]);

  return { history, loadMore };
}
