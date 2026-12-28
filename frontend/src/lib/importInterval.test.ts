import { describe, expect, it } from 'vitest';
import { IMPORT_INTERVAL_OPTIONS, staleAfterMs } from './importInterval';

const MINUTE = 60_000;

describe('IMPORT_INTERVAL_OPTIONS', () => {
  it('1分から60分まで、1分刻みで選べる', () => {
    expect(IMPORT_INTERVAL_OPTIONS).toHaveLength(60);
    expect(IMPORT_INTERVAL_OPTIONS[0]).toBe(1);
    expect(IMPORT_INTERVAL_OPTIONS.at(-1)).toBe(60);
    expect(new Set(IMPORT_INTERVAL_OPTIONS).size).toBe(60);
  });
});

describe('staleAfterMs', () => {
  it('ふだんは1時間', () => {
    for (const minutes of [1, 10, 55]) expect(staleAfterMs(minutes)).toBe(60 * MINUTE);
  });

  it('間隔が長いときは、次の取り込みが届くまで古いとみなさない', () => {
    expect(staleAfterMs(60)).toBe(65 * MINUTE);
  });
});
