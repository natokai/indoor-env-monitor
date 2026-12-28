/** 画面の更新間隔（DSN-0093。天気・体調・取り込んだ記録を取り直す） */
export const POLL_INTERVAL_MS = 60_000;

/**
 * 表示用のタイムゾーン（バックエンドの TZ_DISPLAY と同じ値にする）。
 * グラフの時刻軸はブラウザのタイムゾーンで描かれるため、PC も同じタイムゾーンであること。
 */
export const DISPLAY_TIME_ZONE = 'Asia/Tokyo';

/** 最後の記録がこれより古ければ、値を薄くする（DSN-0101。取得間隔が長いときは lib/importInterval.ts で延ばす） */
export const STALE_AFTER_MS = 60 * 60 * 1000;
