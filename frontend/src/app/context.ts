/** 画面全体で共有する状態（App が用意する） */
import { createContext, useContext } from 'react';
import type { DashboardSnapshot } from '../hooks/useDashboardSnapshot';
import type { PollingState } from '../hooks/usePolling';
import type { MetricKey } from '../lib/metrics';
import type { Period } from '../lib/period';
import type { ViewId } from './views';

export type ColorScheme = 'light' | 'dark';

export interface AppState {
  /** 見本の画面か（DSN-0111） */
  sample: boolean;
  /** 最新の値一式（60秒ごとに取り直す） */
  snapshot: PollingState<DashboardSnapshot>;
  /** 保存のたびに増える。各画面のデータの取り直しに使う */
  dataVersion: number;
  reload: () => void;
  navigate: (view: ViewId) => void;
  /** 体調の画面で開いている日（今日なら null） */
  conditionDate: string | null;
  /** 体調の画面で、その日の記録を開く（今日なら null） */
  openCondition: (date: string | null) => void;
  /** いま使っている外観（グラフの色を取り直すのに使う） */
  scheme: ColorScheme;
  trendMetric: MetricKey;
  setTrendMetric: (metric: MetricKey) => void;
  trendPeriod: Period;
  setTrendPeriod: (period: Period) => void;
}

export const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const state = useContext(AppContext);
  if (!state) throw new Error('useApp must be used inside <App>');
  return state;
}
