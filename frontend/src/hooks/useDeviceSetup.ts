import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import { loadImages, type FirmwareManifest } from '../lib/deviceSetup/firmware';
import { SetupFlow, type SetupState } from '../lib/deviceSetup/setupFlow';

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

type UsbModule = typeof import('../lib/deviceSetup/usbDevice');

export interface DeviceSetup {
  state: SetupState;
  /** 準備の操作。書き込みの部品を読み込むまでは null */
  flow: SetupFlow | null;
}

/** 端末の準備（DSN-0048）。画面を閉じたら、端末との接続も閉じる */
export function useDeviceSetup(manifest: FirmwareManifest, onDone: () => void): DeviceSetup {
  const [state, setState] = useState<SetupState>({ step: 'start' });
  const [flow, setFlow] = useState<SetupFlow | null>(null);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);

  const create = useCallback(
    ({ requestUsbDevice }: UsbModule) =>
      new SetupFlow(manifest, {
        requestDevice: requestUsbDevice,
        loadImages,
        pair: api.pairDevice,
        sleep,
        onState: (next) => {
          setState(next);
          if (next.step === 'done') done.current();
        },
      }),
    [manifest],
  );

  // 端末を選ぶ画面は、ボタンを押した直後でないと出せない。押す前に部品を読み込んでおく
  useEffect(() => {
    let created: SetupFlow | null = null;
    let cancelled = false;
    void import('../lib/deviceSetup/usbDevice').then((module) => {
      if (cancelled) return;
      created = create(module);
      setFlow(created);
    });
    return () => {
      cancelled = true;
      void created?.close();
    };
  }, [create]);

  // 書き込みの途中で閉じようとしたら、ブラウザに確かめてもらう
  const writing = state.step === 'writing';
  useEffect(() => {
    if (!writing) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [writing]);

  return { state, flow };
}
