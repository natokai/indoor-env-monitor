import { useApp } from '../app/context';
import { PageHeader } from '../components/PageHeader';
import { ViewSkeleton } from '../components/Skeleton';
import { ComfortRangesSection } from './settings/ComfortRangesSection';
import { CorrectionSection } from './settings/CorrectionSection';
import { DeviceSection } from './settings/DeviceSection';
import { ImportIntervalSection } from './settings/ImportIntervalSection';
import { SensorLogSection } from './settings/SensorLogSection';
import { WeatherPlaceSection } from './settings/WeatherPlaceSection';

/** 設定（DSN-0089）：地域・基準値の設定・測定値の補正・センサ情報の取得間隔・端末の準備と、直近の取得ログ */
export function SettingsView() {
  const { snapshot } = useApp();
  const settings = snapshot.data?.settings;
  return (
    <>
      <PageHeader title="設定" />
      {settings ? (
        <div className="stack">
          <WeatherPlaceSection place={settings.weather_place} />
          <ComfortRangesSection saved={settings.comfort_ranges} />
          <CorrectionSection correction={settings.indoor_correction} />
          <ImportIntervalSection saved={settings.import_interval_min} />
          <DeviceSection paired={settings.device_paired} />
          <SensorLogSection />
        </div>
      ) : (
        <ViewSkeleton rows={[[260], [260], [300], [180], [140], [260]]} />
      )}
    </>
  );
}
