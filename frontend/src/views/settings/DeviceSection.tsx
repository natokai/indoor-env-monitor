import { useApp } from '../../app/context';
import { REAL_DEVICE_SETUP_URL, SAMPLE_URL } from '../../sample';

/** 端末の準備（FR-0001）と、見本（FR-0070）への入り口 */
export function DeviceSection({ paired }: { paired: boolean }) {
  const { sample } = useApp();
  if (sample) return <SampleDeviceSection />;
  return (
    <section className="card setting" aria-labelledby="setting-device">
      <h2 id="setting-device">端末</h2>
      <p className="setting-note">
        {paired
          ? 'ルーターや Wi-Fi のパスワードを変えたとき、端末を取り替えたときは、USB でつないで設定し直します。'
          : '端末をまだ準備していません。USB でつなぐと、画面の案内だけで使い始められます。'}
      </p>
      <p className="foot setup-actions">
        <a className="link" href="#device-setup">
          {paired ? 'Wi-Fi を変える・端末を準備し直す ›' : '端末を準備する ›'}
        </a>
        <a className="link" href={SAMPLE_URL}>
          見本を見る ›
        </a>
      </p>
    </section>
  );
}

/** 端末は本物が1つだけなので、見本からは準備せず、本物の画面へ移る */
function SampleDeviceSection() {
  return (
    <section className="card setting" aria-labelledby="setting-device">
      <h2 id="setting-device">端末</h2>
      <p className="setting-note">見本では、端末とつながりません。端末を準備すると、自分の部屋の値を見られます。</p>
      <p className="foot">
        <a className="link" href={REAL_DEVICE_SETUP_URL}>
          見本を終わって、端末を準備する ›
        </a>
      </p>
    </section>
  );
}
