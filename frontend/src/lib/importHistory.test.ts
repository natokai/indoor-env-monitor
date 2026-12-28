import { describe, expect, it } from 'vitest';
import type { DeviceImportLog } from '../api/types';
import { addPage, EMPTY_HISTORY, failLoading, IMPORT_PAGE_SIZE, nextCursor, startLoading } from './importHistory';

/** 新しい順の履歴 count 件（from 番目から） */
function logs(count: number, from = 0): DeviceImportLog[] {
  return Array.from({ length: count }, (_, i) => ({
    ts: new Date(Date.UTC(2026, 10, 3) - (from + i) * 60_000).toISOString(),
    result: 'ok',
    records_lost: false,
  }));
}

describe('importHistory', () => {
  it('最初は、まだ何も読んでいない', () => {
    expect(EMPTY_HISTORY).toEqual({ logs: [], status: 'loading' });
    expect(nextCursor(EMPTY_HISTORY)).toBeUndefined();
  });

  it('1ページ分そろって返ってきたら、続きがある', () => {
    const first = addPage(EMPTY_HISTORY, logs(IMPORT_PAGE_SIZE), undefined);

    expect(first.status).toBe('ready');
    expect(nextCursor(first)).toBe(first.logs.at(-1)?.ts);
  });

  it('続きは、読んだ分の後ろに足す', () => {
    const first = addPage(EMPTY_HISTORY, logs(IMPORT_PAGE_SIZE), undefined);
    const second = addPage(startLoading(first), logs(3, IMPORT_PAGE_SIZE), nextCursor(first));

    expect(second).toEqual({ logs: logs(IMPORT_PAGE_SIZE + 3), status: 'complete' });
  });

  it('1ページに足りなければ、もう問い合わせない', () => {
    expect(addPage(EMPTY_HISTORY, logs(IMPORT_PAGE_SIZE - 1), undefined).status).toBe('complete');
    expect(addPage(EMPTY_HISTORY, [], undefined).status).toBe('complete');
  });

  it('先頭から読み直したら、前の分を置き換える', () => {
    const old = addPage(EMPTY_HISTORY, logs(IMPORT_PAGE_SIZE, 1), undefined);
    const fresh = logs(IMPORT_PAGE_SIZE);

    expect(addPage(old, fresh, undefined).logs).toEqual(fresh);
  });

  it('失敗しても、読んだ分と続きの位置は残す', () => {
    const first = addPage(EMPTY_HISTORY, logs(IMPORT_PAGE_SIZE), undefined);
    const failed = failLoading(startLoading(first));

    expect(failed).toEqual({ logs: first.logs, status: 'failed' });
    expect(nextCursor(failed)).toBe(nextCursor(first));
  });
});
