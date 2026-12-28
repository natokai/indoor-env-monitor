import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ScrollTable } from './ScrollTable';

function render(count: number): string {
  return renderToStaticMarkup(
    <ScrollTable
      labelledBy="title"
      columns={[{ label: '番号', width: '80px' }, { label: '名前' }]}
      rows={Array.from({ length: count }, (_, i) => i)}
      renderRow={(row, rowIndex) => (
        <tr key={row} aria-rowindex={rowIndex}>
          <td>{row}</td>
          <td>行{row}</td>
        </tr>
      )}
    />,
  );
}

describe('ScrollTable', () => {
  it('表を、キー操作でもスクロールできる枠に入れ、見出しの行を付ける', () => {
    const html = render(3);
    expect(html).toMatch(/^<div class="scroll-table"[^>]*role="region"[^>]*aria-labelledby="title"[^>]*tabindex="0"/i);
    expect(html).toContain('<th scope="col">番号</th><th scope="col">名前</th>');
  });

  it('少なければ、すべての行を描く', () => {
    expect(render(3).match(/<td>行\d+<\/td>/g)).toHaveLength(3);
  });

  it('多ければ一部だけを描き、残りの高さと全体の行数を持つ', () => {
    const html = render(10_000);
    expect((html.match(/<td>行\d+<\/td>/g) ?? []).length).toBeLessThan(100);
    expect(html).toContain('aria-rowcount="10001"');
    expect(html).toContain('<tr aria-rowindex="2"><td>0</td>');
    expect(html).toMatch(/<tr class="scroll-table-space" aria-hidden="true"/);
  });
});
