import { describe, expect, it } from 'vitest';
import { COMFORT_RANGES } from '../test/renderView';
import { comfortRangeErrors, isSameComfortRanges, toComfortDraft, toComfortRanges } from './comfortRanges';

const DRAFT = toComfortDraft(COMFORT_RANGES);

describe('toComfortRanges', () => {
  it('保存してある値を入力欄に戻しても、同じ値になる', () => {
    const saved = { ...COMFORT_RANGES, co2_max_ppm: 800, temperature_min_c: 20.5 };
    expect(toComfortRanges(toComfortDraft(saved))).toEqual(saved);
  });

  it.each([
    ['co2_max_ppm', '-1'],
    ['co2_max_ppm', '40001'],
    ['co2_max_ppm', '999.5'],
    ['temperature_min_c', '-10.1'],
    ['temperature_max_c', '60.1'],
    ['temperature_max_c', '27.55'],
    ['humidity_min_pct', '-1'],
    ['humidity_max_pct', '101'],
    ['humidity_max_pct', '69.5'],
    ['humidity_max_pct', ''],
  ] as const)('%s に「%s」は保存できない', (field, text) => {
    const draft = { ...DRAFT, [field]: text };
    expect(toComfortRanges(draft)).toBeNull();
    expect(comfortRangeErrors(draft).map((error) => error.fields)).toEqual([[field]]);
  });

  it.each([
    ['temperature_min_c', '28', ['temperature_min_c', 'temperature_max_c'], '温度の下限は、上限より小さい値にしてください'],
    ['humidity_max_pct', '39', ['humidity_min_pct', 'humidity_max_pct'], '湿度の下限は、上限より小さい値にしてください'],
  ] as const)('%s を「%s」にして下限が上限以上になると、保存できない', (field, text, fields, message) => {
    const draft = { ...DRAFT, [field]: text };
    expect(toComfortRanges(draft)).toBeNull();
    expect(comfortRangeErrors(draft)).toEqual([{ fields, message }]);
  });

  it('保存できないときは、入力できる範囲を伝える', () => {
    expect(comfortRangeErrors({ ...DRAFT, co2_max_ppm: '', temperature_min_c: '99' }).map((e) => e.message)).toEqual([
      '温度の下限は、−10〜60℃（0.1℃刻み）で入力してください',
      'CO2の上限は、0〜40,000ppm（1ppm刻み）で入力してください',
    ]);
  });

  it('保存できる入力なら、何も伝えない', () => {
    expect(comfortRangeErrors(DRAFT)).toEqual([]);
  });
});

describe('isSameComfortRanges', () => {
  it('1つでも違えば、変えたとみなす', () => {
    expect(isSameComfortRanges(COMFORT_RANGES, { ...COMFORT_RANGES })).toBe(true);
    for (const field of Object.keys(COMFORT_RANGES)) {
      expect(isSameComfortRanges(COMFORT_RANGES, { ...COMFORT_RANGES, [field]: 1 })).toBe(false);
    }
  });
});
