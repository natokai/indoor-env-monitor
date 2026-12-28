import type { DeviceImportLog, IndoorReading } from '../../api/types';
import { Icon } from '../../components/Icon';
import { formatHm, formatRelative } from '../../lib/datetime';
import { SAMPLE_URL } from '../../sample';

interface FreshnessProps {
  /** 室内の最後の記録 */
  reading: IndoorReading | null;
  /** 最後の自動の取り込み（まだなければ null） */
  lastImport: DeviceImportLog | null;
  /** 端末の準備が済んでいるか */
  paired: boolean;
  stale: boolean;
  now: number;
}

/** 概要の一文に添える、最後の記録の時刻と、端末の準備がまだのとき・つながらないときの案内（FR-0044、FR-0050） */
export function Freshness({ reading, lastImport, paired, stale, now }: FreshnessProps) {
  return (
    <>
      {reading && (
        <p className={`fresh${stale ? ' fresh--stale' : ''}`}>
          <Icon name="clock" />
          {formatHm(Date.parse(reading.ts))} の記録（{formatRelative(Date.parse(reading.ts), now)}）
        </p>
      )}
      {!paired && (
        <p className="fresh">
          <Icon name="alert" />
          端末をまだ準備していません。
          <a className="link" href="#device-setup">
            端末を準備する ›
          </a>
          <a className="link" href={SAMPLE_URL}>
            先に見本を見る ›
          </a>
        </p>
      )}
      {paired && lastImport?.result === 'failed' && (
        <p className="fresh fresh--stale">
          <Icon name="alert" />
          端末につながりませんでした。端末の電源と Wi-Fi を確認してください
        </p>
      )}
    </>
  );
}
