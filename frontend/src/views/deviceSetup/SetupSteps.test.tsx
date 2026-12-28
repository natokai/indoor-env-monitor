import { describe, expect, it } from 'vitest';
import { SETUP_ERROR_TEXTS, type SetupErrorCode } from '../../lib/deviceSetup/setupError';
import type { SetupState } from '../../lib/deviceSetup/setupFlow';
import { renderView } from '../../test/renderView';
import { FirmwareMissing, UnsupportedBrowser } from '../DeviceSetupView';
import { SetupSteps } from './SetupSteps';

const render = (state: SetupState) => renderView(<SetupSteps state={state} flow={null} />);
const HOME = { name: 'home', rssi: -40, secured: true };

describe('端末の準備の画面', () => {
  it('いまの段階を示す', () => {
    const html = render({ step: 'wifi', networks: [HOME], configured: false, failed: false });
    expect(html).toMatch(/<li class="is-done">USB でつなぐ/);
    expect(html).toMatch(/<li aria-current="step">Wi-Fi を選ぶ/);
  });

  it('書き込みの部品を読み込むまで、始められない', () => {
    expect(render({ step: 'start' })).toMatch(/<button[^>]*disabled=""[^>]*>端末を選ぶ/);
  });

  it('消えるものを、書き込む前に知らせる', () => {
    expect(render({ step: 'confirm', reason: 'new' })).toContain('すべて消えます');
    expect(render({ step: 'confirm', reason: 'update' })).toContain('記録は残ります');
    expect(render({ step: 'confirm', reason: 'reset' })).toContain('まだ取り込んでいない記録');
  });

  it('パスワードの行き先を、入力欄のそばに書く', () => {
    const html = render({ step: 'wifi', networks: [HOME], configured: false, failed: false });
    expect(html).toContain('type="password"');
    expect(html).toContain('端末にだけ送ります');
    expect(html).toContain('<option value="home" selected="">home</option>');
  });

  it('探している間は、つなげない。見つからなければ、名前を入力できる', () => {
    const searching = render({ step: 'wifi', networks: null, configured: false, failed: false });
    expect(searching).toContain('探しています');
    expect(searching).toMatch(/<button[^>]*disabled=""[^>]*>つなぐ/);
    expect(render({ step: 'wifi', networks: [], configured: false, failed: false })).toContain('名前（SSID）');
  });

  it('前の Wi-Fi が残っているときだけ、そのまま進める', () => {
    const wifi = { step: 'wifi', networks: [HOME], failed: false } as const;
    expect(render({ ...wifi, configured: true })).toContain('今の Wi-Fi のまま進む');
    expect(render({ ...wifi, configured: false })).not.toContain('今の Wi-Fi のまま進む');
  });

  it.each(Object.keys(SETUP_ERROR_TEXTS) as SetupErrorCode[])('止まった理由（%s）と、次にすることを出す', (code) => {
    const html = render({ step: 'failed', code });
    expect(html).toContain(SETUP_ERROR_TEXTS[code].title);
    expect(html).toContain(code === 'key_mismatch' ? '端末を消して準備し直す' : 'もう一度始める');
  });
});

describe('準備を始められないとき', () => {
  it('使えるブラウザと、開くアドレスを出す', () => {
    const html = renderView(<UnsupportedBrowser url="http://localhost:8000/#device-setup" />);
    expect(html).toContain('Microsoft Edge');
    expect(html).toContain('http://localhost:8000/#device-setup');
  });

  it('書き込むファイルがなければ、作り方を出す', () => {
    expect(renderView(<FirmwareMissing />)).toContain('build-firmware.ps1');
  });
});
