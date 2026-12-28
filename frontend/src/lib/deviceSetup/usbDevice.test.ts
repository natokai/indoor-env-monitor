import { describe, expect, it } from 'vitest';
import { isFlashEncrypted } from './usbDevice';

describe('isFlashEncrypted', () => {
  it.each([
    [0b0000000, false],
    [0b0000001, true],
    [0b0000011, false], // 開発モードで、いったん無効に戻したもの
    [0b0000111, true],
    [0b1111111, true], // リリースモード
  ])('FLASH_CRYPT_CNT が %i なら %s', (count, encrypted) => {
    // ほかのビットには左右されない
    expect(isFlashEncrypted((count << 20) | 0x000f_ffff)).toBe(encrypted);
    expect(isFlashEncrypted(((count << 20) | 0xf800_0000) >>> 0)).toBe(encrypted);
  });
});
