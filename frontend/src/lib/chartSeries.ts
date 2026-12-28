/** API のデータから、推移のグラフ（DSN-0087）の系列を組み立てる */
import type { ConditionLevel, DailyCondition, IndoorReading, OutdoorReading } from '../api/types';
import { zonedDateToEpochMs } from './datetime';
import { METRICS, type MetricKey } from './metrics';
import { PERIODS, type Period } from './period';
import { insertGaps, toPoints, type ChartPoint } from './timeSeries';

export interface ConditionMarker {
  /** その日の正午（UNIX ミリ秒） */
  x: number;
  condition: ConditionLevel;
}

export interface MetricSeries {
  indoor: ChartPoint[];
  /** 外の値（CO2 は null） */
  outdoor: ChartPoint[] | null;
  conditionMarkers: ConditionMarker[];
}

export interface MetricSeriesSource {
  period: Period;
  indoor: readonly IndoorReading[];
  weather: readonly OutdoorReading[];
  conditions: readonly DailyCondition[];
}

const MARKER_HOUR = 12;

export function buildMetricSeries(metric: MetricKey, source: MetricSeriesSource): MetricSeries {
  const config = PERIODS[source.period];
  const definition = METRICS[metric];
  const outdoor = definition.outdoor;
  return {
    indoor: insertGaps(toPoints(source.indoor, definition.indoor), config.indoorGapMs),
    outdoor: outdoor ? insertGaps(toPoints(source.weather, outdoor), config.weatherGapMs) : null,
    conditionMarkers: config.showConditions
      ? source.conditions.map((c) => ({
          x: zonedDateToEpochMs(c.date, MARKER_HOUR),
          condition: c.condition,
        }))
      : [],
  };
}
