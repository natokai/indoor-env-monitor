import { useEffect, type CSSProperties, type ReactElement } from 'react';
import { useRowWindow } from '../hooks/useRowWindow';

/** 1行の高さ（px）。描く行の計算に使うので、行の中身は折り返さない */
const ROW_HEIGHT = 40;

export interface ScrollTableColumn {
  label: string;
  /** 幅（CSS の値）。なければ残りの幅を使う */
  width?: string;
}

interface ScrollTableProps<Row> {
  /** 表の名前にする見出しの id */
  labelledBy: string;
  columns: readonly ScrollTableColumn[];
  rows: readonly Row[];
  /** 1行分の <tr>（key を付ける）。rowIndex は、見出しを1行目と数えた番号（aria-rowindex に使う） */
  renderRow: (row: Row, rowIndex: number) => ReactElement;
  /** 最後の行に近づいたときに呼ぶ（続きがなければ渡さない） */
  onNearEnd?: () => void;
}

/** 見出しを固定し、中でスクロールする表。何行あっても、見えている行の前後だけを描く */
export function ScrollTable<Row>({ labelledBy, columns, rows, renderRow, onNearEnd }: ScrollTableProps<Row>) {
  const { containerRef, start, end } = useRowWindow(rows.length, ROW_HEIGHT);
  const nearEnd = end === rows.length;
  useEffect(() => {
    if (nearEnd) onNearEnd?.();
  }, [nearEnd, onNearEnd]);

  return (
    <div
      ref={containerRef}
      className="scroll-table"
      role="region"
      aria-labelledby={labelledBy}
      tabIndex={0}
      style={{ '--row-height': `${ROW_HEIGHT}px` } as CSSProperties}
    >
      <table className="data-table" aria-labelledby={labelledBy} aria-rowcount={rows.length + 1}>
        <colgroup>
          {columns.map(({ label, width }) => (
            <col key={label} style={{ width }} />
          ))}
        </colgroup>
        <thead>
          <tr aria-rowindex={1}>
            {columns.map(({ label }) => (
              <th key={label} scope="col">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <Space rows={start} columns={columns.length} />
          {rows.slice(start, end).map((row, i) => renderRow(row, start + i + 2))}
          <Space rows={rows.length - end} columns={columns.length} />
        </tbody>
      </table>
    </div>
  );
}

/** 描いていない行の分の高さ */
function Space({ rows, columns }: { rows: number; columns: number }) {
  if (rows === 0) return null;
  return (
    <tr className="scroll-table-space" aria-hidden="true">
      <td colSpan={columns} style={{ height: rows * ROW_HEIGHT }} />
    </tr>
  );
}
