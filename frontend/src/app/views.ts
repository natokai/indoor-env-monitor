/** 画面の一覧（DSN-0092）。URL のハッシュ（#overview など）で切り替える */

/** メニューに並べる画面 */
export type MenuViewId = 'overview' | 'health' | 'trends' | 'review' | 'settings';
export type ViewId = MenuViewId | 'health-records' | 'sensor-logs' | 'device-setup';

interface MenuView {
  id: MenuViewId;
  label: string;
  /** メニューで、この項目の上に線を引くか */
  divided?: boolean;
}

/** メニューの順 */
export const MENU_VIEWS: readonly MenuView[] = [
  { id: 'overview', label: '概要' },
  { id: 'health', label: '体調' },
  { id: 'trends', label: '推移' },
  { id: 'review', label: '振り返り' },
  { id: 'settings', label: '設定', divided: true },
];

interface SubView {
  id: ViewId;
  label: string;
  /** この画面を開く元の画面 */
  parent: MenuViewId;
}

/** メニューに並べず、ほかの画面から開く画面 */
const SUB_VIEWS: readonly SubView[] = [
  { id: 'health-records', label: '体調の記録', parent: 'health' },
  { id: 'sensor-logs', label: 'センサ情報取得ログ', parent: 'settings' },
  { id: 'device-setup', label: '端末の準備', parent: 'settings' },
];

const VIEWS: readonly { id: ViewId; label: string }[] = [...MENU_VIEWS, ...SUB_VIEWS];

const DEFAULT_VIEW: ViewId = 'overview';

export function viewFromHash(hash: string): ViewId {
  const id = hash.replace(/^#/, '');
  return VIEWS.find((v) => v.id === id)?.id ?? DEFAULT_VIEW;
}

export function viewLabel(id: ViewId): string {
  return VIEWS.find((v) => v.id === id)?.label ?? '';
}

/** メニューで選んだ状態にする項目 */
export function menuViewOf(id: ViewId): ViewId {
  return SUB_VIEWS.find((v) => v.id === id)?.parent ?? id;
}
