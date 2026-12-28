import { useCallback, useEffect, useState } from 'react';
import { viewFromHash, type ViewId } from '../app/views';

/** URL のハッシュで画面を切り替える（ルーターのライブラリは使わない。DSN-0092） */
export function useHashView(): [ViewId, (view: ViewId) => void] {
  const [view, setView] = useState<ViewId>(() => viewFromHash(window.location.hash));

  useEffect(() => {
    const handleChange = () => setView(viewFromHash(window.location.hash));
    window.addEventListener('hashchange', handleChange);
    return () => window.removeEventListener('hashchange', handleChange);
  }, []);

  const navigate = useCallback((next: ViewId) => {
    // ブラウザの「戻る」で前の画面に戻れるよう、履歴に残す
    if (window.location.hash !== `#${next}`) window.location.hash = next;
  }, []);

  return [view, navigate];
}
