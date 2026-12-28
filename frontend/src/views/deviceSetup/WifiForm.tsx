import { useState, type FormEvent } from 'react';
import { isValidWifi, type WifiNetwork } from '../../lib/deviceSetup/wifi';

interface WifiFormProps {
  /** 電波の強い順。まだ探しているうちは null */
  networks: readonly WifiNetwork[] | null;
  configured: boolean;
  failed: boolean;
  onConnect: (ssid: string, password: string) => void;
  onKeep: () => void;
}

/** 一覧にない Wi-Fi を選ぶ項目の値（Wi-Fi の名前は空にならないので、重ならない） */
const OTHER = '';

/** 端末がつなぐ Wi-Fi を選ぶ（FR-0005） */
export function WifiForm({ networks, configured, failed, onConnect, onKeep }: WifiFormProps) {
  // null：まだ選んでいない（いちばん電波の強いものを選んでおく）
  const [selected, setSelected] = useState<string | null>(null);
  const [typedName, setTypedName] = useState('');
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);

  const choice = selected ?? networks?.[0]?.name ?? OTHER;
  const ssid = choice === OTHER ? typedName : choice;

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    onConnect(ssid, password);
  };

  return (
    <>
      <h2>端末をつなぐ Wi-Fi を選ぶ</h2>
      {failed && (
        <p className="setting-error" role="alert">
          Wi-Fi につながりませんでした。名前とパスワードを確かめて、もう一度入れてください。
        </p>
      )}
      {configured && (
        <p>
          前に設定した Wi-Fi が残っています。変えないなら、
          <button type="button" className="link" onClick={onKeep}>
            今の Wi-Fi のまま進む ›
          </button>
        </p>
      )}
      <form className="setting-form" onSubmit={handleSubmit}>
        <label className="setting-link">
          Wi-Fi の名前
          {networks == null ? (
            <span role="status">近くの Wi-Fi を探しています…</span>
          ) : (
            <select value={choice} onChange={(event) => setSelected(event.target.value)}>
              {networks.map(({ name }) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
              <option value={OTHER}>一覧にない Wi-Fi（名前を入力）</option>
            </select>
          )}
        </label>
        {networks != null && choice === OTHER && (
          <label className="setting-link">
            名前（SSID）
            <input
              type="text"
              value={typedName}
              autoComplete="off"
              spellCheck={false}
              onChange={(event) => setTypedName(event.target.value)}
            />
          </label>
        )}
        <label className="setting-link">
          パスワード
          <input
            type={visible ? 'text' : 'password'}
            value={password}
            autoComplete="off"
            spellCheck={false}
            onChange={(event) => {
              // 入力している間に電波の強さの順が変わっても、選んだ Wi-Fi を変えない
              setSelected(choice);
              setPassword(event.target.value);
            }}
          />
        </label>
        <label className="setting-inline">
          <input type="checkbox" checked={visible} onChange={(event) => setVisible(event.target.checked)} />
          パスワードを表示する
        </label>
        <p className="setting-note">
          パスワードは、USB ケーブルを通して端末にだけ送ります。インターネットには送らず、この PC にも保存しません。端末の中には残ります。
        </p>
        <button
          type="submit"
          className="btn btn-primary"
          disabled={networks == null || !isValidWifi(ssid, password)}
        >
          つなぐ
        </button>
      </form>
      <details>
        <summary>自分の Wi-Fi が出ないとき</summary>
        <ul className="setup-list">
          <li>端末がつながるのは 2.4GHz の Wi-Fi だけです。5GHz だけの名前は出ません。</li>
          <li>WPA2 以上で保護された Wi-Fi だけを出しています。</li>
          <li>端末をルーターに近づけると、出ることがあります。</li>
        </ul>
      </details>
    </>
  );
}
