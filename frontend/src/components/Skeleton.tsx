import type { CSSProperties } from 'react';

/** 読み込み中の灰色の仮表示（DSN-0094） */
export function Skeleton({ height, width }: { height: number; width?: CSSProperties['width'] }) {
  return <div className="sk" style={{ height, width }} aria-hidden="true" />;
}

/** 画面の形に近い仮表示。読み上げには「読み込み中」と伝える */
export function ViewSkeleton({ rows }: { rows: readonly (readonly number[])[] }) {
  return (
    <div className="stack" role="status" aria-label="読み込み中">
      {rows.map((heights, i) => (
        <div key={i} className="sk-row" style={{ gridTemplateColumns: `repeat(${heights.length}, minmax(0, 1fr))` }}>
          {heights.map((height, j) => (
            <Skeleton key={j} height={height} />
          ))}
        </div>
      ))}
    </div>
  );
}
