import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { IndoorReading } from '../../api/types';
import { COMFORT_RANGES } from '../../test/renderView';
import { InsightCard } from './InsightCard';

const READINGS: IndoorReading[] = [
  { ts: '2026-11-05T02:00:00+09:00', co2_ppm: 1200, temperature_c: 22, humidity_pct: null },
];

function render(readings: IndoorReading[] | undefined): string {
  return renderToStaticMarkup(<InsightCard readings={readings} ranges={COMFORT_RANGES} onOpen={() => undefined} />);
}

describe('InsightCard', () => {
  it('温度・湿度・CO2 が基準値に収まっていたかどうかだけを、文字で出す', () => {
    const texts = [...render(READINGS).matchAll(/>([^<>]+)</g)].map((match) => match[1]);
    expect(texts).toEqual([
      '気づき',
      '過去24時間',
      '温度',
      '基準値内',
      '湿度',
      '記録なし',
      'CO2',
      '基準値を外れた時間あり',
    ]);
  });

  it('枠の全体が、振り返りを開くボタンになる', () => {
    const html = render(READINGS);
    expect(html).toMatch(/^<button type="button" class="card tile"[^>]*>.*<\/button>$/);
    expect(html.match(/<button/g)).toHaveLength(1);
    expect(html).toContain(
      'aria-label="気づき。過去24時間の温度は基準値内、湿度は記録なし、CO2は基準値を外れた時間あり。振り返りを見る"',
    );
    expect(html).not.toContain('振り返りを見る ›');
  });

  it('読み込み中は、判定を出さない', () => {
    const html = render(undefined);
    expect(html).toContain('読み込み中…');
    expect(html).not.toContain('記録なし');
  });
});
