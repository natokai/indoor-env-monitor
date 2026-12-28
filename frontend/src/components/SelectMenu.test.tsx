import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { SelectMenu } from './SelectMenu';

const OPTIONS = [
  { value: 'a', label: 'エー' },
  { value: 'b', label: 'ビー' },
] as const;
const noop = () => undefined;

describe('SelectMenu', () => {
  it('選んでいる項目を、選んだ状態の見た目で出す', () => {
    const html = renderToStaticMarkup(<SelectMenu label="種類" options={OPTIONS} value="b" onChange={noop} />);
    expect(html).toContain('class="seg seg-select is-active"');
    expect(html).toContain('aria-label="種類"');
    expect(html).toContain('<option value="b" selected="">ビー</option>');
  });

  it('何も選んでいなければ、案内の文字を出す', () => {
    const html = renderToStaticMarkup(
      <SelectMenu label="種類" options={OPTIONS} value={null} placeholder="選ぶ" onChange={noop} />,
    );
    expect(html).toContain('class="seg seg-select"');
    expect(html).toMatch(/<option value="" disabled="" hidden="" selected="">選ぶ<\/option>/);
  });
});
