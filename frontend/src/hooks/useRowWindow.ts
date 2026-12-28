import { useEffect, useRef, useState } from 'react';
import { rowWindow, visibleRows } from '../lib/rowWindow';

/** 枠の高さを測るまでに描く行数 */
const INITIAL_VISIBLE_ROWS = 20;

/** スクロールする枠（containerRef を付ける）の中で、描く行の範囲 */
export function useRowWindow(total: number, rowHeight: number) {
  const containerRef = useRef<HTMLDivElement>(null);
  // 行の番号で持ち、1行分動くまでは描き直さない
  const [first, setFirst] = useState(0);
  const [count, setCount] = useState(INITIAL_VISIBLE_ROWS);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const measure = () => {
      const visible = visibleRows(container.scrollTop, container.clientHeight, rowHeight);
      setFirst(visible.first);
      setCount(visible.count);
    };
    const observer = new ResizeObserver(measure); // 観察を始めたときにも1回呼ばれる
    observer.observe(container);
    container.addEventListener('scroll', measure, { passive: true });
    return () => {
      observer.disconnect();
      container.removeEventListener('scroll', measure);
    };
  }, [rowHeight]);

  return { containerRef, ...rowWindow({ first, count }, total) };
}
