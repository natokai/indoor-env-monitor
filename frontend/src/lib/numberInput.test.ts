import { describe, expect, it } from 'vitest';
import { describeInputRule, parseNumberInput } from './numberInput';

const RULE = { range: { min: -10, max: 60 }, digits: 1 };

describe('parseNumberInput', () => {
  it.each([
    ['-10', -10],
    ['60', 60],
    ['20.5', 20.5],
    [' 7 ', 7],
  ])('「%s」は使える', (text, value) => {
    expect(parseNumberInput(text, RULE)).toBe(value);
  });

  it.each(['', ' ', 'abc', '-10.1', '60.1', '20.55', 'Infinity', 'NaN'])('「%s」は使えない', (text) => {
    expect(parseNumberInput(text, RULE)).toBeNull();
  });
});

describe('describeInputRule', () => {
  it('入力できる範囲と刻みを伝える', () => {
    expect(describeInputRule(RULE, '℃')).toBe('−10〜60℃（0.1℃刻み）');
    expect(describeInputRule({ range: { min: 0, max: 40_000 }, digits: 0 }, 'ppm')).toBe('0〜40,000ppm（1ppm刻み）');
  });
});
