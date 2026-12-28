import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../api/client';
import { SetupError } from './setupError';
import { SetupFlow, type DetectedFirmware, type SetupDevice, type SetupState, type WriteOptions } from './setupFlow';
import type { WifiNetwork } from './wifi';

const MANIFEST = { version: '1.2.0', parts: [{ path: 'co2-monitor.bin', offset: 0x10000 }] };
const HOME: WifiNetwork = { name: 'home', rssi: -40, secured: true };

class FakeDevice implements SetupDevice {
  firmware: DetectedFirmware | null = null;
  networks: WifiNetwork[] = [HOME];
  password = 'correct-password';
  writeError: Error | null = null;
  written: WriteOptions[] = [];
  watching = false;
  closed = false;

  detect() {
    return Promise.resolve(this.firmware);
  }

  write(_images: unknown, options: WriteOptions) {
    if (this.writeError) return Promise.reject(this.writeError);
    options.onProgress(0.5);
    this.written.push(options);
    this.firmware = {
      version: MANIFEST.version,
      wifiConfigured: !options.erase && (this.firmware?.wifiConfigured ?? false),
    };
    return Promise.resolve();
  }

  waitUntilStarted() {
    return this.firmware ? Promise.resolve(this.firmware) : Promise.reject(new SetupError('not_started'));
  }

  watchNetworks(onChange: (networks: WifiNetwork[]) => void) {
    this.watching = true;
    onChange(this.networks);
    return () => {
      this.watching = false;
      return Promise.resolve();
    };
  }

  connectWifi(_ssid: string, password: string) {
    // 端末は1度に1つの命令しか受けないので、探すのを止めてからつなぐ
    expect(this.watching).toBe(false);
    return Promise.resolve(password === this.password);
  }

  close() {
    this.closed = true;
    return Promise.resolve();
  }
}

let device: FakeDevice;
let states: SetupState[];
const pair = vi.fn<() => Promise<unknown>>();
const requestDevice = vi.fn<() => Promise<SetupDevice | null>>();
let flow: SetupFlow;

beforeEach(() => {
  device = new FakeDevice();
  states = [];
  pair.mockReset().mockResolvedValue({ device_paired: true });
  requestDevice.mockReset().mockResolvedValue(device);
  flow = new SetupFlow(MANIFEST, {
    requestDevice,
    loadImages: () => Promise.resolve([]),
    pair,
    sleep: () => Promise.resolve(),
    onState: (state) => states.push(state),
  });
});

const last = () => states.at(-1);
const steps = () => states.map(({ step }) => step);

describe('SetupFlow', () => {
  it('新しい端末は、確かめてから消して書き込み、Wi-Fi と鍵を入れて終わる', async () => {
    await flow.start();
    expect(last()).toEqual({ step: 'confirm', reason: 'new' });
    expect(device.written).toEqual([]);

    await flow.write('new');
    expect(device.written[0]?.erase).toBe(true);
    expect(states).toContainEqual({ step: 'writing', percent: 50 });
    expect(last()).toEqual({ step: 'wifi', networks: [HOME], configured: false, failed: false });

    await flow.connectWifi('home', device.password);
    expect(steps().slice(-3)).toEqual(['connecting', 'pairing', 'done']);
    expect(device.closed).toBe(true);
  });

  it('同じ版が入っていれば、書き込まずに Wi-Fi へ進む', async () => {
    device.firmware = { version: '1.2.0', wifiConfigured: true };
    await flow.start();
    expect(last()).toEqual({ step: 'wifi', networks: [HOME], configured: true, failed: false });

    await flow.keepWifi();
    expect(last()).toEqual({ step: 'done' });
    expect(device.written).toEqual([]);
  });

  it('別の版が入っていれば、設定と記録を残して新しくする', async () => {
    device.firmware = { version: '1.1.0', wifiConfigured: true };
    await flow.start();
    expect(last()).toEqual({ step: 'confirm', reason: 'update' });

    await flow.write('update');
    expect(device.written[0]?.erase).toBe(false);
    expect(last()).toMatchObject({ step: 'wifi', configured: true });
  });

  it('端末を選ばずに閉じたら、最初に戻る', async () => {
    requestDevice.mockResolvedValue(null);
    await flow.start();
    expect(last()).toEqual({ step: 'start' });
  });

  it('Wi-Fi につながらなければ、もう一度選んでもらう', async () => {
    device.firmware = { version: '1.2.0', wifiConfigured: false };
    await flow.start();
    await flow.connectWifi('home', 'wrong-password');
    expect(last()).toMatchObject({ step: 'wifi', failed: true });
    expect(pair).not.toHaveBeenCalled();
    expect(device.closed).toBe(false);
  });

  it('つながった直後に端末が見つからなくても、何回か試す', async () => {
    pair.mockRejectedValueOnce(new ApiError(502, 'unreachable')).mockRejectedValueOnce(new ApiError(502, 'unreachable'));
    device.firmware = { version: '1.2.0', wifiConfigured: true };
    await flow.start();
    await flow.keepWifi();
    expect(pair).toHaveBeenCalledTimes(3);
    expect(last()).toEqual({ step: 'done' });
  });

  it.each([
    ['unreachable', 4, true],
    ['window_closed', 1, true],
    ['key_mismatch', 1, false], // 続けて消せるように、つないだままにする
    ['Database is unavailable', 1, true],
  ])('鍵を設定できない理由が %s なら、%i 回で止める', async (detail, attempts, closed) => {
    pair.mockRejectedValue(new ApiError(502, detail));
    device.firmware = { version: '1.2.0', wifiConfigured: true };
    await flow.start();
    await flow.keepWifi();
    expect(pair).toHaveBeenCalledTimes(attempts);
    expect(last()).toEqual({ step: 'failed', code: detail.includes(' ') ? 'unknown' : detail });
    expect(device.closed).toBe(closed);
  });

  it('ほかの PC で準備した端末は、消して準備し直せる', async () => {
    pair.mockRejectedValueOnce(new ApiError(409, 'key_mismatch'));
    device.firmware = { version: '1.2.0', wifiConfigured: true };
    await flow.start();
    await flow.keepWifi();

    flow.confirmReset();
    expect(last()).toEqual({ step: 'confirm', reason: 'reset' });
    await flow.write('reset');
    expect(device.written[0]?.erase).toBe(true);
    await flow.connectWifi('home', device.password);
    expect(last()).toEqual({ step: 'done' });
  });

  it.each([
    [new SetupError('encrypted'), 'encrypted'],
    [new Error('bug'), 'unknown'],
  ])('書き込めなければ、理由を出して接続を閉じる（%s）', async (error, code) => {
    device.writeError = error;
    await flow.start();
    await flow.write('new');
    expect(last()).toEqual({ step: 'failed', code });
    expect(device.closed).toBe(true);
  });

  it('画面を閉じたら、接続を閉じて、あとの状態は出さない', async () => {
    device.firmware = { version: '1.2.0', wifiConfigured: false };
    await flow.start();
    const count = states.length;
    await flow.close();
    expect(device.closed).toBe(true);
    await flow.start();
    expect(states).toHaveLength(count);
  });
});
