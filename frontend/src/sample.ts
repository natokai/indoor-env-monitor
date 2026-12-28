/**
 * 見本モード（DSN-0111 / FR-0070）。同じ画面を `/sample/` で開くと、架空の値を出す。
 * 本物と見本は別のページなので、切り替えるとすべて読み直し、値が混ざらない。
 */

/** 見本の画面。どの画面から始めても、概要を開く */
export const SAMPLE_URL = '/sample/#overview';
/** 見本を終わって、本物の画面へ戻る */
export const REAL_URL = '/#overview';
export const REAL_DEVICE_SETUP_URL = '/#device-setup';

export function isSampleMode(): boolean {
  return /^\/sample(\/|$)/.test(window.location.pathname);
}

/** API のパス（`/api/...`）を、いまのモードのものにする */
export function apiPath(path: string): string {
  return isSampleMode() ? `/sample${path}` : path;
}
