import { describe, expect, it } from 'vitest';
import { valueExtent } from './stats';

describe('valueExtent', () => {
  it('ignores nulls', () => {
    expect(
      valueExtent([
        { x: 0, y: 3 },
        { x: 1, y: null },
        { x: 2, y: -1 },
      ]),
    ).toEqual({ min: -1, max: 3 });
    expect(valueExtent([])).toBeNull();
  });
});
