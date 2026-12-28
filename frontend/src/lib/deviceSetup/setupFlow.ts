/**
 * 端末の準備の進め方（DSN-0048 / FR-0009）：
 * 端末を選ぶ → 中身を確かめる →（要るときだけ）書き込む → Wi-Fi → 鍵 → 完了
 */
import { ApiError } from '../../api/client';
import type { DevicePairingErrorCode } from '../../api/types';
import type { FirmwareImage, FirmwareManifest } from './firmware';
import { SetupError, type SetupErrorCode } from './setupError';
import { selectableNetworks, type WifiNetwork } from './wifi';

export interface DetectedFirmware {
  version: string;
  wifiConfigured: boolean;
}

export interface WriteOptions {
  /** 書き込む前に、端末の中身（設定と記録）をすべて消す */
  erase: boolean;
  /** 0〜1 */
  onProgress: (ratio: number) => void;
}

/** USB でつないだ端末（usbDevice.ts） */
export interface SetupDevice {
  /** 配布用のファームウェアが入っていれば、その版。なければ null */
  detect(): Promise<DetectedFirmware | null>;
  write(images: readonly FirmwareImage[], options: WriteOptions): Promise<void>;
  /** 書き込んだあとの起動を待つ */
  waitUntilStarted(): Promise<DetectedFirmware>;
  /** 見つけた Wi-Fi が変わるたびに知らせる。返り値を呼んで止める */
  watchNetworks(onChange: (networks: WifiNetwork[]) => void): () => Promise<void>;
  /** つながらなければ false */
  connectWifi(ssid: string, password: string): Promise<boolean>;
  close(): Promise<void>;
}

/** 書き込む理由。update だけは、端末の設定と記録を残す */
export type WriteReason = 'new' | 'update' | 'reset';

export type SetupState =
  | { step: 'start' }
  | { step: 'checking' }
  | { step: 'confirm'; reason: WriteReason }
  | { step: 'writing'; percent: number }
  | { step: 'starting' }
  | {
      step: 'wifi';
      /** まだ探しているうちは null */
      networks: readonly WifiNetwork[] | null;
      /** 前に設定した Wi-Fi が残っているか */
      configured: boolean;
      /** 直前に試した Wi-Fi につながらなかったか */
      failed: boolean;
    }
  | { step: 'connecting' }
  | { step: 'pairing' }
  | { step: 'done' }
  | { step: 'failed'; code: SetupErrorCode };

export interface SetupDeps {
  requestDevice: () => Promise<SetupDevice | null>;
  loadImages: (manifest: FirmwareManifest) => Promise<FirmwareImage[]>;
  /** バックエンドに、端末への鍵の設定を頼む */
  pair: () => Promise<unknown>;
  sleep: (ms: number) => Promise<void>;
  onState: (state: SetupState) => void;
}

/** Wi-Fi につながった直後は、名前で端末が見つかるまで少しかかる */
const PAIR_ATTEMPTS = 4;
const PAIR_RETRY_MS = 3_000;

const PAIRING_ERRORS: readonly DevicePairingErrorCode[] = ['unreachable', 'key_mismatch', 'window_closed'];

export class SetupFlow {
  private device: SetupDevice | null = null;
  private stopWatching: (() => Promise<void>) | null = null;
  private closed = false;
  private readonly manifest: FirmwareManifest;
  private readonly deps: SetupDeps;

  constructor(manifest: FirmwareManifest, deps: SetupDeps) {
    this.manifest = manifest;
    this.deps = deps;
  }

  /** 端末を選んでもらい、中身を確かめる。選ぶ画面を出すので、ボタンを押したときに呼ぶ */
  start(): Promise<void> {
    return this.run(async () => {
      await this.release();
      const device = await this.deps.requestDevice();
      if (!device) {
        this.show({ step: 'start' });
        return;
      }
      this.device = device;
      this.show({ step: 'checking' });
      const firmware = await device.detect();
      if (!firmware) this.show({ step: 'confirm', reason: 'new' });
      else if (firmware.version !== this.manifest.version) this.show({ step: 'confirm', reason: 'update' });
      else this.askWifi(firmware.wifiConfigured, false);
    });
  }

  write(reason: WriteReason): Promise<void> {
    return this.run(async () => {
      const device = this.connectedDevice();
      this.show({ step: 'writing', percent: 0 });
      const images = await this.deps.loadImages(this.manifest);
      await device.write(images, {
        erase: reason !== 'update',
        onProgress: (ratio) => this.show({ step: 'writing', percent: Math.floor(ratio * 100) }),
      });
      this.show({ step: 'starting' });
      const { wifiConfigured } = await device.waitUntilStarted();
      this.askWifi(wifiConfigured, false);
    });
  }

  connectWifi(ssid: string, password: string): Promise<void> {
    return this.run(async () => {
      const device = this.connectedDevice();
      this.show({ step: 'connecting' });
      await this.stopScan();
      if (await device.connectWifi(ssid, password)) await this.pair();
      else this.askWifi(false, true);
    });
  }

  /** 前に設定した Wi-Fi のまま進む */
  keepWifi(): Promise<void> {
    return this.run(async () => {
      await this.stopScan();
      await this.pair();
    });
  }

  /** ほかの PC で準備した端末を、消して準備し直す */
  confirmReset(): void {
    this.show({ step: 'confirm', reason: 'reset' });
  }

  /** 画面を閉じるとき。端末を、ほかの画面やアプリが使えるようにする */
  async close(): Promise<void> {
    this.closed = true;
    await this.release();
  }

  private async pair(): Promise<void> {
    this.show({ step: 'pairing' });
    for (let attempt = 1; ; attempt += 1) {
      try {
        await this.deps.pair();
        break;
      } catch (error) {
        const failure = toPairingError(error);
        if (failure.code !== 'unreachable' || attempt === PAIR_ATTEMPTS || this.closed) throw failure;
        await this.deps.sleep(PAIR_RETRY_MS);
      }
    }
    await this.release();
    this.show({ step: 'done' });
  }

  private askWifi(configured: boolean, failed: boolean): void {
    this.show({ step: 'wifi', networks: null, configured, failed });
    if (this.closed || !this.device) return;
    this.stopWatching = this.device.watchNetworks((networks) =>
      this.show({ step: 'wifi', networks: selectableNetworks(networks), configured, failed }),
    );
  }

  private async stopScan(): Promise<void> {
    const stop = this.stopWatching;
    this.stopWatching = null;
    await stop?.();
  }

  private async release(): Promise<void> {
    const device = this.device;
    this.device = null;
    // 探すのをやめる合図だけを送る。端末が応答しなくても、閉じるのを待たせない
    void this.stopScan();
    await device?.close();
  }

  private connectedDevice(): SetupDevice {
    if (!this.device) throw new SetupError('usb_lost');
    return this.device;
  }

  private async run(action: () => Promise<void>): Promise<void> {
    try {
      await action();
    } catch (error) {
      const code = error instanceof SetupError ? error.code : 'unknown';
      // 消して準備し直すときは、選んだ端末をそのまま使う
      if (code !== 'key_mismatch') await this.release();
      this.show({ step: 'failed', code });
    }
  }

  private show(state: SetupState): void {
    if (!this.closed) this.deps.onState(state);
  }
}

function toPairingError(error: unknown): SetupError {
  const code = PAIRING_ERRORS.find((known) => error instanceof ApiError && error.message === known);
  return new SetupError(code ?? 'unknown', error);
}
