import { describe, expect, it } from 'vitest';
import { correctedValue, correctionErrors, toCorrection, toDraft } from './correction';

const ZERO = { co2: '0', temperature: '0', humidity: '0' };

describe('toCorrection', () => {
  it('入力した文字を、保存する形にする', () => {
    expect(toCorrection({ co2: '-30', temperature: '-1.2', humidity: '4' })).toEqual({
      co2_ppm: -30,
      temperature_c: -1.2,
      humidity_pct: 4,
    });
  });

  it('保存してある値を入力欄に戻しても、同じ値になる', () => {
    const saved = { co2_ppm: 15, temperature_c: 0.3, humidity_pct: -2 };
    expect(toCorrection(toDraft(saved))).toEqual(saved);
  });

  it.each([
    ['co2', '1001'],
    ['co2', '0.5'],
    ['temperature', '-10.1'],
    ['temperature', '0.25'],
    ['humidity', '31'],
    ['humidity', '1.5'],
    ['temperature', ''],
    ['temperature', 'abc'],
  ] as const)('%s に「%s」は保存できない', (metric, text) => {
    const draft = { ...ZERO, [metric]: text };
    expect(toCorrection(draft)).toBeNull();
    expect(correctionErrors(draft).map((error) => error.metric)).toEqual([metric]);
  });

  it.each([
    ['co2', '-1000'],
    ['temperature', '10'],
    ['temperature', '-9.7'],
    ['humidity', '-30'],
  ] as const)('%s に「%s」は保存できる', (metric, text) => {
    expect(correctionErrors({ ...ZERO, [metric]: text })).toEqual([]);
  });

  it('保存できないときは、入力できる範囲を伝える', () => {
    expect(correctionErrors({ ...ZERO, temperature: '99' })[0]?.message).toBe(
      '温度の補正は、−10〜10℃（0.1℃刻み）で入力してください',
    );
  });
});

describe('correctedValue', () => {
  it('端末の値に補正を足す', () => {
    expect(correctedValue('temperature', 24.1, '-1.2')).toBeCloseTo(22.9);
    expect(correctedValue('co2', 842, '-30')).toBe(812);
  });

  it('あり得ない値にはしない', () => {
    expect(correctedValue('humidity', 98, '5')).toBe(100);
    expect(correctedValue('co2', 40, '-100')).toBe(0);
  });

  it('端末の値がないか、保存できない入力なら、出さない', () => {
    expect(correctedValue('co2', null, '0')).toBeNull();
    expect(correctedValue('co2', 842, '')).toBeNull();
    expect(correctedValue('co2', 842, '5000')).toBeNull();
  });
});
