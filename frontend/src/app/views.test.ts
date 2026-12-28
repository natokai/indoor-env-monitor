import { describe, expect, it } from 'vitest';
import { MENU_VIEWS, menuViewOf, viewFromHash, viewLabel } from './views';

describe('views', () => {
  it('メニューのどの画面も、ハッシュで直接開ける', () => {
    expect(MENU_VIEWS.map((view) => viewFromHash(`#${view.id}`))).toEqual([
      'overview',
      'health',
      'trends',
      'review',
      'settings',
    ]);
  });

  it('体調の記録は、メニューに並べず、体調の画面の下に置く', () => {
    expect(viewFromHash('#health-records')).toBe('health-records');
    expect(viewLabel('health-records')).toBe('体調の記録');
    expect(menuViewOf('health-records')).toBe('health');
    expect(menuViewOf('settings')).toBe('settings');
  });

  it('センサ情報取得ログは、メニューに並べず、設定の画面の下に置く', () => {
    expect(viewFromHash('#sensor-logs')).toBe('sensor-logs');
    expect(viewLabel('sensor-logs')).toBe('センサ情報取得ログ');
    expect(menuViewOf('sensor-logs')).toBe('settings');
  });

  it('端末の準備は、メニューに並べず、設定の画面の下に置く', () => {
    expect(viewFromHash('#device-setup')).toBe('device-setup');
    expect(viewLabel('device-setup')).toBe('端末の準備');
    expect(menuViewOf('device-setup')).toBe('settings');
  });

  it('知らないハッシュと、なくした画面のハッシュなら、概要を開く', () => {
    for (const hash of ['', '#calibration', '#device', '#device-imports']) {
      expect(viewFromHash(hash)).toBe('overview');
    }
  });
});
