import { useCallback, useEffect, useState } from 'react';
import type { ColorScheme } from '../app/context';

/** 外観の選択（DSN-0096）。auto は OS の設定に合わせる */
export type ThemePreference = 'auto' | 'light' | 'dark';

/** index.html の最初のスクリプトも同じキーを読む（読み込み中に色が切り替わらないように） */
const STORAGE_KEY = 'co2-monitor.theme';
const NEXT: Readonly<Record<ThemePreference, ThemePreference>> = {
  auto: 'light',
  light: 'dark',
  dark: 'auto',
};
const DARK_QUERY = '(prefers-color-scheme: dark)';

function readPreference(): ThemePreference {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    return saved === 'light' || saved === 'dark' ? saved : 'auto';
  } catch {
    return 'auto'; // ブラウザの保存が使えないときは OS に合わせる
  }
}

/** <html data-theme> を変え、選択を覚える */
function applyPreference(preference: ThemePreference): void {
  const root = document.documentElement;
  if (preference === 'auto') delete root.dataset.theme;
  else root.dataset.theme = preference;
  try {
    if (preference === 'auto') window.localStorage.removeItem(STORAGE_KEY);
    else window.localStorage.setItem(STORAGE_KEY, preference);
  } catch {
    // 保存できなくても、この画面を開いている間は効く
  }
}

export function useTheme() {
  const [preference, setPreference] = useState<ThemePreference>(readPreference);
  const [systemDark, setSystemDark] = useState(() => window.matchMedia(DARK_QUERY).matches);

  useEffect(() => {
    const query = window.matchMedia(DARK_QUERY);
    const handleChange = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    query.addEventListener('change', handleChange);
    return () => query.removeEventListener('change', handleChange);
  }, []);

  useEffect(() => applyPreference(preference), [preference]);

  const cycle = useCallback(() => {
    const next = NEXT[preference];
    // 描き直す前に色を切り替える（グラフは描くときに CSS の変数を読むため）
    applyPreference(next);
    setPreference(next);
  }, [preference]);

  const scheme: ColorScheme = preference === 'auto' ? (systemDark ? 'dark' : 'light') : preference;

  return { preference, scheme, cycle };
}
