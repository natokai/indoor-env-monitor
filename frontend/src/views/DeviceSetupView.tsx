import { useEffect, useState } from 'react';
import { useApp } from '../app/context';
import { PageHeader } from '../components/PageHeader';
import { useDeviceSetup } from '../hooks/useDeviceSetup';
import { loadManifest, type FirmwareManifest } from '../lib/deviceSetup/firmware';
import { SetupSteps } from './deviceSetup/SetupSteps';
import { DeviceSection } from './settings/DeviceSection';

/** 端末の準備（DSN-0090）：USB でつないだ端末に、ファームウェア・Wi-Fi・鍵を順に入れる */
export function DeviceSetupView() {
  return (
    <>
      <PageHeader eyebrow="設定" title="端末の準備">
        <a className="btn btn-secondary" href="#settings">
          設定に戻る
        </a>
      </PageHeader>
      <DeviceSetupContent />
    </>
  );
}

function DeviceSetupContent() {
  const { sample } = useApp();
  if (sample) return <DeviceSection paired={false} />;
  return 'serial' in navigator ? <FirmwareLoader /> : <UnsupportedBrowser url={window.location.href} />;
}

export function UnsupportedBrowser({ url }: { url: string }) {
  return (
    <section className="card setting setup">
      <h2>Microsoft Edge か Google Chrome で開いてください</h2>
      <p>このブラウザには、USB の端末とやり取りする機能がありません。</p>
      <p>
        Windows に入っている Microsoft Edge を開き、アドレスバーに次を入れると、続きができます。準備が済めば、ほかのブラウザでも使えます。
      </p>
      <p>
        <code className="setup-url">{url}</code>
      </p>
    </section>
  );
}

type Loaded = { manifest: FirmwareManifest | null } | { error: string } | undefined;

function FirmwareLoader() {
  const [loaded, setLoaded] = useState<Loaded>();
  useEffect(() => {
    const controller = new AbortController();
    loadManifest(controller.signal).then(
      (manifest) => setLoaded({ manifest }),
      (error: unknown) => {
        if (!controller.signal.aborted) setLoaded({ error: error instanceof Error ? error.message : String(error) });
      },
    );
    return () => controller.abort();
  }, []);

  if (!loaded) return <p role="status">読み込み中…</p>;
  if ('error' in loaded) {
    return (
      <p className="setting-error" role="alert">
        書き込むファイルを読み込めませんでした（{loaded.error}）
      </p>
    );
  }
  return loaded.manifest ? <DeviceSetup manifest={loaded.manifest} /> : <FirmwareMissing />;
}

export function FirmwareMissing() {
  return (
    <section className="card setting setup">
      <h2>端末に書き込むファイルがありません</h2>
      <p>
        ソースコードから動かしているときは、先に <code>scripts\build-firmware.ps1</code> でファームウェアをビルドし、画面をビルドし直してください。
      </p>
    </section>
  );
}

function DeviceSetup({ manifest }: { manifest: FirmwareManifest }) {
  const { reload } = useApp();
  const { state, flow } = useDeviceSetup(manifest, reload);
  return <SetupSteps state={state} flow={flow} />;
}
