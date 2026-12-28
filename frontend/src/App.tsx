import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
  type ComponentType,
} from 'react';
import { AppContext, type AppState } from './app/context';
import { viewLabel, type ViewId } from './app/views';
import { SampleBanner } from './components/SampleBanner';
import { Sidebar } from './components/Sidebar';
import { ViewSkeleton } from './components/Skeleton';
import { useDashboardSnapshot } from './hooks/useDashboardSnapshot';
import { useHashView } from './hooks/useHashView';
import { useTheme } from './hooks/useTheme';
import type { MetricKey } from './lib/metrics';
import type { Period } from './lib/period';
import { isSampleMode } from './sample';
import { DeviceSetupView } from './views/DeviceSetupView';
import { HealthRecordsView } from './views/HealthRecordsView';
import { HealthView } from './views/HealthView';
import { OverviewView } from './views/OverviewView';
import { ReviewView } from './views/ReviewView';
import { SensorLogsView } from './views/SensorLogsView';
import { SettingsView } from './views/SettingsView';

// グラフ（Chart.js）は推移の画面だけで使うので、開いたときに読み込む
const TrendsView = lazy(async () => ({ default: (await import('./views/TrendsView')).TrendsView }));

const VIEW_COMPONENTS: Readonly<Record<ViewId, ComponentType>> = {
  overview: OverviewView,
  health: HealthView,
  'health-records': HealthRecordsView,
  trends: TrendsView,
  review: ReviewView,
  settings: SettingsView,
  'sensor-logs': SensorLogsView,
  'device-setup': DeviceSetupView,
};

const APP_TITLE = '室内環境モニター';

/** 画面全体の枠：左のメニューと、画面の切り替え（DSN-0092） */
export function App() {
  const theme = useTheme();
  const [view, navigate] = useHashView();
  const [dataVersion, reload] = useReducer((version: number) => version + 1, 0);
  const snapshot = useDashboardSnapshot(dataVersion);
  const [trendMetric, setTrendMetric] = useState<MetricKey>('temperature');
  const [trendPeriod, setTrendPeriod] = useState<Period>('24h');
  const [conditionDate, setConditionDate] = useState<string | null>(null);
  const mainRef = useRef<HTMLElement>(null);
  const sample = isSampleMode();

  // 画面を切り替えたら、上に戻して見出しを読み上げられるようにする
  const firstView = useRef(true);
  useEffect(() => {
    document.title = `${viewLabel(view)} - ${APP_TITLE}`;
    if (firstView.current) {
      firstView.current = false;
      return;
    }
    window.scrollTo({ top: 0 });
    mainRef.current?.focus({ preventScroll: true });
  }, [view]);

  const openCondition = useCallback(
    (date: string | null) => {
      setConditionDate(date);
      navigate('health');
    },
    [navigate],
  );
  // メニューなどから体調を開いたときは、前に選んだ日ではなく今日を出す
  const openView = useCallback(
    (next: ViewId) => {
      setConditionDate(null);
      navigate(next);
    },
    [navigate],
  );
  const state = useMemo<AppState>(
    () => ({
      sample,
      snapshot,
      dataVersion,
      reload,
      navigate: openView,
      conditionDate,
      openCondition,
      scheme: theme.scheme,
      trendMetric,
      setTrendMetric,
      trendPeriod,
      setTrendPeriod,
    }),
    [sample, snapshot, dataVersion, openView, conditionDate, openCondition, theme.scheme, trendMetric, trendPeriod],
  );

  const CurrentView = VIEW_COMPONENTS[view];
  return (
    <AppContext.Provider value={state}>
      <div className="app">
        <Sidebar
          view={view}
          onNavigate={openView}
          theme={theme.preference}
          onCycleTheme={theme.cycle}
        />
        <main ref={mainRef} className="main" tabIndex={-1} aria-labelledby="page-title">
          {sample && <SampleBanner />}
          {snapshot.error && (
            <p className="banner" role="alert">
              サーバーからデータを取得できません（{snapshot.error.message}）。表示は最後に取得できた値です。
            </p>
          )}
          <div className="view" key={view}>
            <Suspense fallback={<ViewSkeleton rows={[[60], [420]]} />}>
              <CurrentView />
            </Suspense>
          </div>
        </main>
      </div>
    </AppContext.Provider>
  );
}
