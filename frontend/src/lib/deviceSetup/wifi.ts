/** 端末が見つけた Wi-Fi（FR-0005） */
export interface WifiNetwork {
  name: string;
  /** 電波の強さ[dBm] */
  rssi: number;
  secured: boolean;
}

/** 選べる Wi-Fi を、電波の強い順に並べる。端末は WPA2 以上にしかつながないので、鍵のないものは除く */
export function selectableNetworks(networks: readonly WifiNetwork[]): WifiNetwork[] {
  return networks
    .filter((network) => network.secured && network.name !== '')
    .sort((a, b) => b.rssi - a.rssi || a.name.localeCompare(b.name));
}

const SSID_MAX_BYTES = 32;
const PASSWORD_MIN_LENGTH = 8;
const PASSWORD_MAX_LENGTH = 64;

export function isValidWifi(ssid: string, password: string): boolean {
  const bytes = new TextEncoder().encode(ssid).length;
  return (
    bytes > 0 &&
    bytes <= SSID_MAX_BYTES &&
    password.length >= PASSWORD_MIN_LENGTH &&
    password.length <= PASSWORD_MAX_LENGTH
  );
}
