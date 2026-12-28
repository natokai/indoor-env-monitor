import { describe, expect, it } from 'vitest';
import { isOutOfRange, levelOf } from './thresholds';

const TEMPERATURE = { min: 18, max: 28 };
const CO2 = { min: null, max: 1000 };

describe('levelOf', () => {
  it('ちょうど上限・下限の値は、範囲の中とする', () => {
    expect([17.9, 18, 28, 28.1].map((value) => levelOf(value, TEMPERATURE))).toEqual([
      'low',
      'within',
      'within',
      'high',
    ]);
  });

  it('下限がなければ、どんなに小さくても範囲の中とする', () => {
    expect([0, 1000, 1001].map((value) => levelOf(value, CO2))).toEqual(['within', 'within', 'high']);
  });
});

describe('isOutOfRange', () => {
  it('上と下のどちらに外れても、範囲の外とする', () => {
    expect([17.9, 23, 28.1].map((value) => isOutOfRange(value, TEMPERATURE))).toEqual([true, false, true]);
  });

  it('値がなければ、範囲の外とは言わない', () => {
    expect(isOutOfRange(null, CO2)).toBe(false);
    expect(isOutOfRange(undefined, CO2)).toBe(false);
  });
});
