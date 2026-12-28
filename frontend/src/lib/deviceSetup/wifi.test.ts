import { describe, expect, it } from 'vitest';
import { isValidWifi, selectableNetworks } from './wifi';

describe('selectableNetworks', () => {
  it('つなげる Wi-Fi だけを、電波の強い順に並べる', () => {
    const networks = [
      { name: 'far', rssi: -80, secured: true },
      { name: 'open', rssi: -30, secured: false },
      { name: 'near', rssi: -40, secured: true },
      { name: '', rssi: -20, secured: true },
    ];
    expect(selectableNetworks(networks).map(({ name }) => name)).toEqual(['near', 'far']);
  });
});

describe('isValidWifi', () => {
  it.each([
    ['home', '12345678', true],
    ['home', '1234567', false],
    ['home', 'x'.repeat(64), true],
    ['home', 'x'.repeat(65), false],
    ['', '12345678', false],
    ['あ'.repeat(10), '12345678', true],
    ['あ'.repeat(11), '12345678', false], // 33 バイト
  ])('名前「%s」、パスワード「%s」', (ssid, password, valid) => {
    expect(isValidWifi(ssid, password)).toBe(valid);
  });
});
