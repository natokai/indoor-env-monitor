import type { ReactNode } from 'react';

interface PageHeaderProps {
  /** 見出しの上に添える短い説明 */
  eyebrow?: string;
  title: string;
  /** 右上に置く操作 */
  children?: ReactNode;
}

/** 各画面の見出し（DSN-0092） */
export function PageHeader({ eyebrow, title, children }: PageHeaderProps) {
  return (
    <header className="page-head">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1 id="page-title">{title}</h1>
      </div>
      {children}
    </header>
  );
}
