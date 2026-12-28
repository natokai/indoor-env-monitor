import { describe, expect, it } from 'vitest';
import { formatSignedNumber } from './format';

describe('formatSignedNumber', () => {
  it('puts a sign in front of the difference', () => {
    expect(formatSignedNumber(3.14, 1)).toBe('+3.1');
    expect(formatSignedNumber(-2, 1)).toBe('−2.0');
    expect(formatSignedNumber(-30.6)).toBe('−31');
  });

  it('shows ± when the difference rounds to zero', () => {
    expect(formatSignedNumber(0.04, 1)).toBe('±0.0');
    expect(formatSignedNumber(-0.4)).toBe('±0');
  });

  it('shows a placeholder without a value', () => {
    expect(formatSignedNumber(null, 1)).toBe('—');
  });
});
