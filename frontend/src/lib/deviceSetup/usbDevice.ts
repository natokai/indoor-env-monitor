/**
 * USB でつないだ端末（DSN-0051、DSN-0050）。書き込みは esptool-js、Wi-Fi の設定は Improv で行う。
 * どちらの部品も大きいので、「端末の準備」を始めたときに読み込む（setupFlow.ts）。
 */
import { ImprovSerial } from '@improv-wifi/serial-sdk/dist/serial';
import { ESPLoader, Transport } from 'esptool-js';
import { FIRMWARE_PROJECT, type FirmwareImage } from './firmware';
import type { DetectedFirmware, SetupDevice, WriteOptions } from './setupFlow';
import { SetupError } from './setupError';
import type { WifiNetwork } from './wifi';

/** ESP32-DevKitC の USB シリアル（CP2102N）の会社の番号。選ぶ画面に、ほかの機器を出さない */
const USB_VENDOR_ID = 0x10c4;
/** 端末のログの速さ（ESPHome の既定）。書き込みも、失敗しにくいようにこの速さのまま行う */
const BAUD_RATE = 115_200;
/** ポートを開くと端末が再起動することがあるので、起動し終わるまで待つ */
const DETECT_TIMEOUT_MS = 6_000;
const BOOT_TIMEOUT_MS = 20_000;
/** 端末は、つながらないと30秒、別の Wi-Fi から変えるときは90秒であきらめる。それより長く待つ */
const WIFI_TIMEOUT_MS = 100_000;

const CHIP_NAME = 'ESP32';
const FLASH_SIZE = '4MB';
/** ESP32 の eFuse の BLOCK0 の先頭。FLASH_CRYPT_CNT（7ビット）の1の数が奇数なら、暗号化が有効 */
const EFUSE_BLK0_RDATA0 = 0x3ff5_a000;
const FLASH_CRYPT_CNT_SHIFT = 20;
const FLASH_CRYPT_CNT_MASK = 0x7f;

/** Improv の状態の番号：Wi-Fi を設定済み */
const IMPROV_PROVISIONED = 4;

/** 部品のログには送ったデータ（Wi-Fi のパスワードを含む）が出るので、どこにも出さない */
const SILENT = { log: () => undefined, error: () => undefined, debug: () => undefined };

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

export function isFlashEncrypted(efuseWord: number): boolean {
  let bits = (efuseWord >>> FLASH_CRYPT_CNT_SHIFT) & FLASH_CRYPT_CNT_MASK;
  let ones = 0;
  for (; bits > 0; bits >>= 1) ones += bits & 1;
  return ones % 2 === 1;
}

/** ブラウザの選ぶ画面で、使う人に端末を選んでもらう。選ばずに閉じたら null */
export async function requestUsbDevice(): Promise<SetupDevice | null> {
  try {
    const port = await navigator.serial.requestPort({ filters: [{ usbVendorId: USB_VENDOR_ID }] });
    return new UsbDevice(port);
  } catch (error) {
    if (error instanceof DOMException && error.name === 'NotFoundError') return null;
    throw error;
  }
}

class UsbDevice implements SetupDevice {
  private improv: ImprovSerial | null = null;
  private readonly port: SerialPort;

  constructor(port: SerialPort) {
    this.port = port;
  }

  async detect(): Promise<DetectedFirmware | null> {
    return this.startImprov(DETECT_TIMEOUT_MS);
  }

  async waitUntilStarted(): Promise<DetectedFirmware> {
    const firmware = await this.startImprov(BOOT_TIMEOUT_MS);
    if (!firmware) throw new SetupError('not_started');
    return firmware;
  }

  async write(images: readonly FirmwareImage[], { erase, onProgress }: WriteOptions): Promise<void> {
    await this.close();
    const transport = new Transport(this.port);
    const loader = new ESPLoader({ transport, baudrate: BAUD_RATE, romBaudrate: BAUD_RATE });
    try {
      await this.enterBootloader(loader);
      await assertWritable(loader);
      try {
        if (erase) await loader.eraseFlash();
        await writeImages(loader, images, onProgress);
      } catch (error) {
        throw new SetupError('write_failed', error);
      }
    } finally {
      // 書き込みに失敗しても、端末を書き込みの状態のままにしない
      await restart(transport, loader);
    }
  }

  watchNetworks(onChange: (networks: WifiNetwork[]) => void): () => Promise<void> {
    if (!this.improv) throw new SetupError('usb_lost');
    return this.improv.subscribeSSIDs((networks) => onChange(networks ?? []));
  }

  async connectWifi(ssid: string, password: string): Promise<boolean> {
    if (!this.improv) throw new SetupError('usb_lost');
    try {
      await this.improv.provision(ssid, password, WIFI_TIMEOUT_MS);
      return true;
    } catch (error) {
      // 端末が断ったときと時間切れは文字列、USB が切れたときなどは Error になる
      if (typeof error === 'string') return false;
      throw new SetupError('usb_lost', error);
    }
  }

  async close(): Promise<void> {
    const improv = this.improv;
    this.improv = null;
    // 抜かれた端末では失敗するが、閉じる相手がもういないだけなので続ける
    await improv?.close().catch(() => undefined);
    if (this.port.readable) await this.port.close().catch(() => undefined);
  }

  private async enterBootloader(loader: ESPLoader): Promise<void> {
    try {
      await loader.main();
    } catch (error) {
      throw new SetupError(isPortBusy(error) ? 'port_busy' : 'no_bootloader', error);
    }
  }

  /** 端末のファームウェアに話しかける。配布用のファームウェアでなければ null */
  private async startImprov(timeoutMs: number): Promise<DetectedFirmware | null> {
    await this.close();
    try {
      await this.port.open({ baudRate: BAUD_RATE, bufferSize: 8192 });
    } catch (error) {
      throw new SetupError('port_busy', error);
    }
    const improv = new ImprovSerial(this.port, SILENT);
    let info;
    try {
      info = await improv.initialize(timeoutMs);
    } catch {
      // 応答がない：何も入っていないか、別のプログラムが入っている
      await this.close();
      return null;
    }
    this.improv = improv;
    if (info?.firmware !== FIRMWARE_PROJECT) {
      await this.close();
      return null;
    }
    return { version: info.version, wifiConfigured: Number(improv.state) === IMPROV_PROVISIONED };
  }
}

function isPortBusy(error: unknown): boolean {
  return error instanceof DOMException && ['NetworkError', 'InvalidStateError'].includes(error.name);
}

/** 書き込むと壊れる端末を断る（何も書かないうちに確かめる） */
async function assertWritable(loader: ESPLoader): Promise<void> {
  if (loader.chip.CHIP_NAME !== CHIP_NAME) throw new SetupError('unsupported_chip');
  if (isFlashEncrypted(await loader.readReg(EFUSE_BLK0_RDATA0))) throw new SetupError('encrypted');
  if ((await loader.detectFlashSize()) !== FLASH_SIZE) throw new SetupError('unsupported_chip');
}

async function writeImages(
  loader: ESPLoader,
  images: readonly FirmwareImage[],
  onProgress: (ratio: number) => void,
): Promise<void> {
  const total = images.reduce((sum, image) => sum + image.data.length, 0);
  const before = images.map((_, i) => images.slice(0, i).reduce((sum, image) => sum + image.data.length, 0));
  await loader.writeFlash({
    fileArray: [...images],
    flashMode: 'keep',
    flashFreq: 'keep',
    flashSize: 'keep',
    eraseAll: false,
    compress: true,
    reportProgress: (index, written, size) => {
      const length = images[index]?.data.length ?? 0;
      onProgress(((before[index] ?? 0) + (written / size) * length) / total);
    },
  });
}

async function restart(transport: Transport, loader: ESPLoader): Promise<void> {
  try {
    await transport.setRTS(true);
    await sleep(100);
    await loader.after('hard_reset');
  } catch {
    // 抜かれた端末は再起動できない。もとの失敗のほうを伝える
  }
  await transport.disconnect().catch(() => undefined);
}
