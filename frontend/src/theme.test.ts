/**
 * 外観ライトの色（index.css）のコントラストを確かめる。
 * 灰色の文字は 7:1（WCAG 2.2 の AAA）、色の付いた文字は 4.5:1（AA）、線は 3:1 以上
 */
import { describe, expect, it } from 'vitest';
import css from './index.css?raw';

/** 最初の :root（ライト）の変数 */
const LIGHT = new Map(
  [...(/:root \{(.*?)\n\}/s.exec(css)?.[1] ?? '').matchAll(/(--[\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2]]),
);

type Rgb = readonly number[];

function rgb(name: string): Rgb {
  const value = LIGHT.get(name) ?? '';
  const reference = /^var\((--[\w-]+)\)$/.exec(value)?.[1];
  if (reference) return rgb(reference);
  const hex = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(value);
  if (!hex) throw new Error(`${name} は #rrggbb で書く（${value}）`);
  return hex.slice(1).map((channel) => parseInt(channel, 16));
}

/** 半透明の色 over を、背景 base に重ねた色 */
function blend(over: Rgb, base: Rgb, alpha: number): Rgb {
  return base.map((channel, i) => (over[i] ?? 0) * alpha + channel * (1 - alpha));
}

function luminance(color: Rgb): number {
  const [r = 0, g = 0, b = 0] = color.map((channel) => {
    const c = channel / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: Rgb, b: Rgb): number {
  const [light = 0, dark = 0] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

const BACKGROUNDS = ['--surface', '--surface-2', '--bg'].map(rgb);
/** 灰色のボタン（--fill を重ねた背景） */
const FILLED_BACKGROUNDS = BACKGROUNDS.map((base) => {
  const [r = 0, g = 0, b = 0, alpha = 0] = (LIGHT.get('--fill')?.match(/[\d.]+/g) ?? []).map(Number);
  return blend([r, g, b], base, alpha);
});

function expectContrast(color: string, backgrounds: readonly Rgb[], minimum: number) {
  for (const background of backgrounds) expect(contrast(rgb(color), background)).toBeGreaterThanOrEqual(minimum);
}

describe('外観ライトの色', () => {
  it.each(['--text', '--text-2', '--text-3'])('%s の文字は、どの背景でも 7:1 以上', (color) => {
    expectContrast(color, BACKGROUNDS, 7);
  });

  it.each(['--text-weak', '--placeholder'])('%s（押せない操作・入力例）も、どの背景でも 4.5:1 以上', (color) => {
    expectContrast(color, BACKGROUNDS, 4.5);
  });

  it.each(['accent', 'good', 'mid', 'warn', 'bad', 'co2', 'temp', 'hum'])(
    '--%s-text の文字は、どの背景でも 4.5:1 以上',
    (name) => expectContrast(`--${name}-text`, BACKGROUNDS, 4.5),
  );

  it('押せる文字は、灰色のボタンの上でも 4.5:1 以上', () => {
    expectContrast('--accent-text', FILLED_BACKGROUNDS, 4.5);
  });

  it.each(['good', 'mid', 'bad'])('選んだ体調（%s）の文字は、その色を薄く塗った上でも 4.5:1 以上', (name) => {
    const alpha = Number(/\.face\[aria-pressed='true'\] \{[^}]*var\(--fc\) (\d+)%/.exec(css)?.[1]) / 100;
    expectContrast(`--${name}-text`, [blend(rgb(`--${name}`), rgb('--surface'), alpha)], 4.5);
  });

  it.each(['--separator', '--outdoor', '--cloud'])('%s の線と図は、どの背景でも 3:1 以上', (color) => {
    expectContrast(color, BACKGROUNDS, 3);
  });

  it('線やアイコンの色を、文字には使わない（文字は -text の付いた色を使う）', () => {
    const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)];
    const misused = rules
      .filter(([, , body = '']) => /(?:^|[\s;])color:\s*var\(--(?:accent|good|mid|warn|bad|co2|temp|hum|fc)\)/.test(body))
      .map(([, selector = '']) => selector.trim().split('\n').at(-1) ?? '')
      .filter((selector) => !selector.endsWith('svg'));
    expect(misused).toEqual([]);
  });
});
