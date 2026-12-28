/** 端末の準備が止まった理由と、画面に出す案内（DSN-0116） */

export type SetupErrorCode =
  | 'port_busy'
  | 'usb_lost'
  | 'no_bootloader'
  | 'unsupported_chip'
  | 'encrypted'
  | 'write_failed'
  | 'not_started'
  | 'unreachable'
  | 'window_closed'
  | 'key_mismatch'
  | 'unknown';

export class SetupError extends Error {
  readonly code: SetupErrorCode;

  constructor(code: SetupErrorCode, cause?: unknown) {
    super(code, { cause });
    this.name = 'SetupError';
    this.code = code;
  }
}

export interface SetupErrorText {
  title: string;
  /** 使う人にしてもらうこと */
  hints: readonly string[];
}

const REPLUG = 'USB ケーブルを抜いて、つなぎ直す';

export const SETUP_ERROR_TEXTS: Readonly<Record<SetupErrorCode, SetupErrorText>> = {
  port_busy: {
    title: '端末との接続を開けませんでした',
    hints: ['端末を使っているほかの画面やアプリを閉じる', REPLUG],
  },
  usb_lost: {
    title: '途中で端末との接続が切れました',
    hints: ['ケーブルがしっかり差さっているか確かめる', REPLUG],
  },
  no_bootloader: {
    title: '端末を書き込みの状態にできませんでした',
    hints: [
      REPLUG,
      '端末の「BOOT」ボタンを押したまま、もう一度始める（書き込みが始まったら離す）',
      'フラッシュ暗号化のリリースモードにした端末には、USB から書き込めません',
    ],
  },
  unsupported_chip: {
    title: 'この端末には書き込めません',
    hints: ['端末が ESP32-DevKitC-32E（フラッシュ 4MB）か確かめる'],
  },
  encrypted: {
    title: 'フラッシュ暗号化を使っている端末です',
    hints: ['ここから書き込むと動かなくなるので、中止しました。端末は変えていません'],
  },
  write_failed: {
    title: '書き込みが終わりませんでした',
    hints: [REPLUG, 'もう一度始める（途中で止まっても、何度でも書き込み直せます）'],
  },
  not_started: {
    title: '書き込んだあと、端末が応答しません',
    hints: [REPLUG, 'もう一度始める'],
  },
  unreachable: {
    title: 'Wi-Fi で端末が見つかりませんでした',
    hints: [
      'この PC が、端末と同じルーターにつながっているか確かめる',
      'ゲスト用の Wi-Fi は使わない（機器どうしの通信が止められていることがあります）',
      REPLUG,
    ],
  },
  window_closed: {
    title: '端末が設定を受け付ける時間（15分）を過ぎました',
    hints: [REPLUG, 'もう一度始める（Wi-Fi の設定は残っています）'],
  },
  key_mismatch: {
    title: 'ほかの PC で準備した端末です',
    hints: ['この PC で使うには、端末を消して準備し直します。端末の中の記録も消えます'],
  },
  unknown: {
    title: '準備を続けられませんでした',
    hints: [REPLUG, 'もう一度始める'],
  },
};
