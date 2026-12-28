import { prerender } from 'react-dom/static';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';

/** 最初に描かれる画面（あとから読み込む画面も待つ） */
async function renderAt(hash: string, pathname = '/'): Promise<string> {
  vi.stubGlobal('window', {
    location: { hash, pathname },
    localStorage: { getItem: () => null },
    matchMedia: () => ({ matches: false }),
  });
  const { prelude } = await prerender(<App />);
  return new Response(prelude).text();
}

describe('App', () => {
  beforeEach(() => vi.stubGlobal('window', undefined));
  afterEach(() => vi.unstubAllGlobals());

  it('推移を開いたとき、初めは温度を選んでおく', async () => {
    const html = await renderAt('#trends');
    expect(html).toContain('<h1 id="page-title">温度</h1>');
    expect(html).toMatch(/<button type="button" aria-pressed="true">温度<\/button>/);
  });

  it('見本のときだけ、架空の値だと示し、本物へ戻れるようにする', async () => {
    const sample = await renderAt('#overview', '/sample/');
    expect(sample).toContain('すべて架空の値です');
    expect(sample).toContain('href="/#overview"');
    expect(await renderAt('#overview')).not.toContain('架空');
  });
});
