/** 長い表のうち、見えている行の前後だけを描くための計算（DSN-0109。行の高さはどれも同じとする） */

/** 見えている範囲の前後に、余分に描いておく行数（速くスクロールしても空白を見せない） */
export const OVERSCAN_ROWS = 10;

/** 枠の中で見えている行 */
export interface VisibleRows {
  first: number;
  count: number;
}

export function visibleRows(scrollTop: number, viewportHeight: number, rowHeight: number): VisibleRows {
  return {
    first: Math.max(0, Math.floor(scrollTop / rowHeight)),
    // 上下の端で切れた行も描けるように、1行多く数える
    count: Math.ceil(viewportHeight / rowHeight) + 1,
  };
}

/** 描く行の範囲（end は含まない） */
export function rowWindow({ first, count }: VisibleRows, total: number): { start: number; end: number } {
  return {
    start: Math.max(0, Math.min(first, total - count) - OVERSCAN_ROWS),
    end: Math.min(total, first + count + OVERSCAN_ROWS),
  };
}
