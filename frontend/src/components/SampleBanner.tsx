import { REAL_URL } from '../sample';

/** 見本を見ている間、どの画面にも出す（FR-0071） */
export function SampleBanner() {
  return (
    <p className="sample-banner" role="note">
      <strong>見本を表示しています。</strong>
      天気も体調も、すべて架空の値です。自由に入力して試せます。入力した内容は、アプリを終わると消えます。
      <a className="btn btn-secondary" href={REAL_URL}>
        見本を終わる
      </a>
    </p>
  );
}
