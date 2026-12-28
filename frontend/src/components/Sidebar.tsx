import { MENU_VIEWS, menuViewOf, type ViewId } from '../app/views';
import type { ThemePreference } from '../hooks/useTheme';
import { Icon } from './Icon';

const THEME_LABELS: Readonly<Record<ThemePreference, string>> = {
  auto: '自動',
  light: 'ライト',
  dark: 'ダーク',
};

interface SidebarProps {
  view: ViewId;
  onNavigate: (view: ViewId) => void;
  theme: ThemePreference;
  onCycleTheme: () => void;
}

/** 左のメニュー（DSN-0092） */
export function Sidebar({ view, onNavigate, theme, onCycleTheme }: SidebarProps) {
  return (
    <nav className="sidebar" aria-label="画面の切り替え">
      <div className="brand">
        <div className="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round">
            <path d="M4 15c2.5 0 2.5-3 5-3s2.5 3 5 3 2.5-3 6-3" />
            <path d="M4 9c2.5 0 2.5-3 5-3s2.5 3 5 3 2.5-3 6-3" />
          </svg>
        </div>
        <div className="brand-name">室内環境モニター</div>
      </div>

      <ul className="nav">
        {MENU_VIEWS.map((item) => (
          <li key={item.id} className={item.divided ? 'nav-divided' : undefined}>
            <a
              className="nav-btn"
              href={`#${item.id}`}
              aria-current={menuViewOf(view) === item.id ? 'page' : undefined}
              onClick={(event) => {
                event.preventDefault();
                onNavigate(item.id);
              }}
            >
              <Icon name={item.id} />
              <span>{item.label}</span>
            </a>
          </li>
        ))}
      </ul>

      <div className="sidebar-foot">
        <button type="button" className="nav-btn" onClick={onCycleTheme}>
          <Icon name="theme" />
          <span>外観：{THEME_LABELS[theme]}</span>
        </button>
      </div>
    </nav>
  );
}
