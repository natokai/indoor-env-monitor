/** 端末に書き込む、配布用のファームウェア（DSN-0052）。scripts/build-firmware.ps1 が作り、画面と一緒に配る */

/** co2-monitor-app.yaml の esphome.project.name と同じ値 */
export const FIRMWARE_PROJECT = 'natokai.co2-monitor';

const MANIFEST_URL = '/firmware/manifest.json';

/** フラッシュの、書き込む場所と中身 */
export interface FirmwarePart {
  path: string;
  offset: number;
}

export interface FirmwareManifest {
  version: string;
  parts: readonly FirmwarePart[];
}

export interface FirmwareImage {
  address: number;
  data: Uint8Array;
}

function isPart(value: unknown): value is FirmwarePart {
  if (typeof value !== 'object' || value === null) return false;
  const { path, offset } = value as Partial<Record<keyof FirmwarePart, unknown>>;
  // 画面と同じ場所のファイルだけを読む
  return typeof path === 'string' && /^[\w.-]+\.bin$/.test(path) && Number.isInteger(offset);
}

/** 一覧の中身を確かめる。形が違えば null */
export function parseManifest(value: unknown): FirmwareManifest | null {
  if (typeof value !== 'object' || value === null) return null;
  const { version, parts } = value as Partial<Record<keyof FirmwareManifest, unknown>>;
  if (typeof version !== 'string' || !Array.isArray(parts) || parts.length === 0) return null;
  return parts.every(isPart) ? { version, parts } : null;
}

/** 書き込むものの一覧。ファームウェアを入れずにビルドした画面なら null */
export async function loadManifest(signal?: AbortSignal): Promise<FirmwareManifest | null> {
  const response = await fetch(MANIFEST_URL, { signal });
  if (!response.ok) return null;
  try {
    return parseManifest(await response.json());
  } catch (error) {
    // 開発用のサーバーは、ないファイルの代わりに HTML を返す
    if (error instanceof SyntaxError) return null;
    throw error;
  }
}

export async function loadImages(manifest: FirmwareManifest): Promise<FirmwareImage[]> {
  return Promise.all(
    manifest.parts.map(async ({ path, offset }) => {
      const response = await fetch(new URL(path, new URL(MANIFEST_URL, window.location.href)));
      if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
      return { address: offset, data: new Uint8Array(await response.arrayBuffer()) };
    }),
  );
}
