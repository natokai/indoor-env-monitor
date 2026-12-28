import { describe, expect, it } from 'vitest';
import type { DeviceImportLog } from '../../api/types';
import { renderView } from '../../test/renderView';
import { SensorLogsContent, SensorLogsView } from '../SensorLogsView';
import { RecentSensorLogs, SensorLogSection } from './SensorLogSection';
import { SensorLogTable } from './SensorLogTable';

function logs(count: number): DeviceImportLog[] {
  return Array.from({ length: count }, (_, i) => ({
    ts: new Date(Date.UTC(2026, 10, 3) - i * 60_000).toISOString(),
    result: 'ok',
    records_lost: false,
  }));
}

const noop = () => undefined;

const MORE_LINK = /<a[^>]*href="#sensor-logs"[^>]*>全て表示/;

describe('設定の画面のセンサ情報取得ログ', () => {
  it('読み終わるまで、ログがないとは言わない', () => {
    const html = renderView(<SensorLogSection />);
    expect(html).toContain('読み込み中');
    expect(html).not.toContain('まだログがありません');
  });

  it('直近の5件を出し、すべてのログは別の画面へのリンクにする', () => {
    const html = renderView(<RecentSensorLogs logs={logs(5)} />);
    expect((html.match(/<td>取得完了<\/td>/g) ?? []).length).toBe(5);
    expect(html).toMatch(MORE_LINK);
  });

  it('5件に足りなければ、ほかのログがないのでリンクを出さない', () => {
    expect(renderView(<RecentSensorLogs logs={logs(4)} />)).not.toMatch(MORE_LINK);
    expect(renderView(<RecentSensorLogs logs={[]} />)).toContain('まだログがありません');
  });
});

describe('センサ情報取得ログの画面', () => {
  it('設定に戻れるようにし、最初の分を読み終わるまで、ログがないとは言わない', () => {
    const html = renderView(<SensorLogsView />);
    expect(html).toContain('<h1 id="page-title">センサ情報取得ログ</h1>');
    expect(html).toMatch(/<a[^>]*href="#settings"[^>]*>設定に戻る<\/a>/);
    expect(html).toContain('読み込み中');
    expect(html).not.toContain('まだログがありません');
  });

  it('見出しの行を付けた表を、枠の中でスクロールさせる', () => {
    const html = renderView(<SensorLogsContent history={{ logs: logs(3), status: 'complete' }} loadMore={noop} />);
    expect(html).toContain('class="scroll-table"');
    expect(html).toContain('<th scope="col">日時</th><th scope="col">結果</th>');
    expect(html).toContain('2026/11/03 09:00');
    expect(html).toContain('全3件');
  });

  it('続きがある間は、すべて出したとは言わない', () => {
    const html = renderView(<SensorLogsContent history={{ logs: logs(100), status: 'ready' }} loadMore={noop} />);
    expect(html).not.toContain('全100件');
    expect(html).toContain('100件');
  });

  it('読めなければ、読んだ分を残して、やり直せるようにする', () => {
    const html = renderView(<SensorLogsContent history={{ logs: logs(2), status: 'failed' }} loadMore={noop} />);
    expect(html).toContain('2026/11/03 09:00');
    expect(html).toContain('もう一度読み込む');
  });

  it('1件もなければ、そのことを示す', () => {
    const html = renderView(<SensorLogsContent history={{ logs: [], status: 'complete' }} loadMore={noop} />);
    expect(html).toContain('まだログがありません');
    expect(html).not.toContain('<table');
  });
});

describe('SensorLogTable', () => {
  it('日時と、取得できたかどうかを表にする', () => {
    const html = renderView(
      <SensorLogTable
        labelledBy="title"
        logs={[
          { ts: '2026-11-03T03:00:00Z', result: 'ok', records_lost: false },
          { ts: '2025-12-31T15:05:00Z', result: 'failed', records_lost: false },
        ]}
      />,
    );
    const cells = [...html.matchAll(/<t[hd](?: [^>]*)?>(.*?)<\/t[hd]>/g)].map((match) => match[1]);
    expect(cells).toEqual(['日時', '結果', '2026/11/03 12:00', '取得完了', '2026/01/01 00:05', '取得失敗']);
  });

  it('取得する前に古い記録が消えていたら、黙って完了にしない', () => {
    const html = renderView(
      <SensorLogTable labelledBy="title" logs={[{ ts: '2026-11-03T03:00:00Z', result: 'ok', records_lost: true }]} />,
    );
    expect(html).toContain('<td>取得完了（古い記録の一部は、取得する前に消えていました）</td>');
  });
});
