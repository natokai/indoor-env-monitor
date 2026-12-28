import { describe, expect, it } from 'vitest';
import { parseManifest } from './firmware';

const PARTS = [{ path: 'co2-monitor.bin', offset: 0x10000 }];

describe('parseManifest', () => {
  it('版と、書き込む場所を読む', () => {
    expect(parseManifest({ version: '0.1.0', parts: PARTS })).toEqual({ version: '0.1.0', parts: PARTS });
  });

  it.each([
    null,
    'text',
    { parts: PARTS },
    { version: '0.1.0' },
    { version: '0.1.0', parts: [] },
    { version: '0.1.0', parts: [{ path: 'a.bin' }] },
    { version: '0.1.0', parts: [{ path: 'https://example.com/a.bin', offset: 0 }] },
    { version: '0.1.0', parts: [{ path: '../a.bin', offset: 0 }] },
  ])('形が違うものと、別の場所のファイルは使わない（%j）', (value) => {
    expect(parseManifest(value)).toBeNull();
  });
});
