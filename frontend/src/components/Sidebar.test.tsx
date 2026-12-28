import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { ViewId } from '../app/views';
import { Sidebar } from './Sidebar';

function renderSidebar(view: ViewId = 'overview'): string {
  return renderToStaticMarkup(
    <Sidebar view={view} onNavigate={() => undefined} theme="auto" onCycleTheme={() => undefined} />,
  );
}

describe('Sidebar', () => {
  it('キー操作の案内と、画面の更新時刻を出さない', () => {
    const html = renderSidebar();
    expect(html).not.toContain('<kbd>');
    expect(html).not.toContain('画面の更新');
  });

  it('出典やライセンスの説明を出さない', () => {
    const html = renderSidebar();
    expect(html).not.toContain('Open-Meteo');
    expect(html).not.toContain('気象庁');
    expect(html).not.toContain('CC BY');
  });

  it('概要・体調・推移・振り返りの順に並べ、線のあとに設定を置く', () => {
    const items = renderSidebar().match(/<li.*?<\/li>/g) ?? [];
    const labels = items.map((item) => item.replace(/<[^>]+>/g, ''));
    expect(labels).toEqual(['概要', '体調', '推移', '振り返り', '設定']);
    expect(items.map((item) => item.includes('nav-divided'))).toEqual([false, false, false, false, true]);
  });

  it('開いている画面だけを、選んだ状態にする', () => {
    const current = renderSidebar('settings').match(/<a[^>]*aria-current[^>]*>/g) ?? [];
    expect(current).toHaveLength(1);
    expect(current[0]).toContain('href="#settings"');
  });

  it('体調の記録を開いている間は、体調を選んだ状態にする', () => {
    const current = renderSidebar('health-records').match(/<a[^>]*aria-current[^>]*>/g) ?? [];
    expect(current).toHaveLength(1);
    expect(current[0]).toContain('href="#health"');
  });

  it('外観の切り替えは残す', () => {
    expect(renderSidebar()).toContain('外観：自動');
  });
});
