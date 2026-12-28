import { useMemo, useState } from 'react';
import { api } from '../api/client';
import type { ComfortRanges, ConditionLevel, DailyCondition, WeatherLatest, WeatherSource } from '../api/types';
import { useApp } from '../app/context';
import { useToast } from '../app/toast';
import { ConditionFaces } from '../components/ConditionFaces';
import { Icon, WeatherIcon, type IconName } from '../components/Icon';
import { MetricTile } from '../components/MetricTile';
import { PageHeader } from '../components/PageHeader';
import { ViewSkeleton } from '../components/Skeleton';
import { useNow } from '../hooks/useNow';
import { useOverviewData, type OverviewData } from '../hooks/useOverviewData';
import { CONDITION_LABELS, isAutoFilled } from '../lib/conditions';
import { formatPaddedDate, todayIsoDate } from '../lib/datetime';
import { formatNumber } from '../lib/format';
import { staleAfterMs } from '../lib/importInterval';
import { boundsOf, METRIC_ORDER, METRICS, type MetricKey } from '../lib/metrics';
import { currentDifference } from '../lib/outdoorDifference';
import { PERIODS } from '../lib/period';
import { describeSaveError } from '../lib/saveError';
import { summarizeAir, type AirSummaryKind } from '../lib/summary';
import { insertGaps, toPoints } from '../lib/timeSeries';
import {
  describeWeatherBasis,
  describeWeatherCode,
  WEATHER_SOURCE_LABELS,
  weatherKind,
} from '../lib/weatherCodes';
import { Freshness } from './overview/Freshness';
import { InsightCard } from './overview/InsightCard';

const SUMMARY_ICONS: Readonly<Record<AirSummaryKind, IconName>> = {
  none: 'clock',
  co2: 'wind',
  temperature: 'thermometer',
  humidity: 'drop',
  partial: 'alert',
  good: 'check',
};

/** 概要（DSN-0084）：「今の空気はどう？」に一言で答える */
export function OverviewView() {
  const { snapshot, dataVersion, navigate, setTrendMetric } = useApp();
  const now = useNow(30_000);
  const overview = useOverviewData(dataVersion);
  const data = snapshot.data;

  const header = <PageHeader title={`概要（${formatPaddedDate(now)}）`} />;
  if (!data) {
    return (
      <>
        {header}
        <ViewSkeleton rows={[[130], [230, 230, 230], [200, 200, 200]]} />
      </>
    );
  }

  const reading = data.indoor;
  const ranges = data.settings.comfort_ranges;
  const summary = summarizeAir(reading, now, ranges, staleAfterMs(data.settings.import_interval_min));
  const openTrend = (metric: MetricKey) => {
    setTrendMetric(metric);
    navigate('trends');
  };

  return (
    <>
      {header}
      <section className={`card hero${summary.warn ? ' hero--warn' : ''}`} aria-live="polite">
        <div className="hero-icon">
          <Icon name={SUMMARY_ICONS[summary.kind]} strokeWidth={2.2} />
        </div>
        <div>
          <h2>{summary.title}</h2>
          <p className="hero-body">{summary.body}</p>
          <Freshness
            reading={reading}
            lastImport={data.lastImport}
            paired={data.settings.device_paired}
            stale={summary.stale}
            now={now}
          />
        </div>
      </section>

      <div className="tiles">
        {METRIC_ORDER.map((key) => (
          <MetricTileForKey
            key={key}
            metric={key}
            ranges={ranges}
            value={reading ? METRICS[key].indoor(reading) : null}
            outdoorDifference={currentDifference(METRICS[key], reading, data.weather.current)}
            stale={summary.stale}
            overview={overview.data}
            onOpen={() => openTrend(key)}
          />
        ))}
      </div>

      <div className="row3">
        <WeatherCard
          weather={data.weather}
          configured={data.settings.weather_place != null}
          now={now}
          onOpenSettings={() => navigate('settings')}
        />
        <TodayConditionCard
          today={data.todayCondition}
          autoFilled={isAutoFilled(todayIsoDate(), data.settings.condition_auto_fill_since)}
          onOpenHealth={() => navigate('health')}
        />
        <InsightCard readings={overview.data?.day} ranges={ranges} onOpen={() => navigate('review')} />
      </div>
    </>
  );
}

function MetricTileForKey({
  metric,
  ranges,
  value,
  outdoorDifference,
  stale,
  overview,
  onOpen,
}: {
  metric: MetricKey;
  ranges: ComfortRanges;
  value: number | null;
  outdoorDifference: number | null;
  stale: boolean;
  overview: OverviewData | undefined;
  onOpen: () => void;
}) {
  const definition = METRICS[metric];
  const points = useMemo(
    () =>
      overview
        ? insertGaps(toPoints(overview.day, definition.indoor), PERIODS['24h'].indoorGapMs)
        : undefined,
    [overview, definition],
  );
  return (
    <MetricTile
      metric={definition}
      bounds={boundsOf(definition, ranges)}
      value={value}
      stale={stale}
      outdoorDifference={outdoorDifference}
      points={points}
      startMs={overview?.startMs ?? 0}
      endMs={overview?.endMs ?? 1}
      onOpen={onOpen}
    />
  );
}

function WeatherCard({
  weather,
  configured,
  now,
  onOpenSettings,
}: {
  weather: WeatherLatest;
  /** 天気の地域を設定してあるか（FR-0047） */
  configured: boolean;
  now: number;
  onOpenSettings: () => void;
}) {
  const { current, today } = weather;
  if (!configured) {
    return (
      <section className="card">
        <h2 className="card-title">外の天気</h2>
        <p className="muted">天気の地域が未設定です。</p>
        <p className="foot">
          <button type="button" className="link" onClick={onOpenSettings}>
            設定で地域を選ぶ ›
          </button>
        </p>
      </section>
    );
  }
  return (
    <section className="card">
      <h2 className="card-title">
        外の天気
        {current && (
          <span className="sub">
            <WeatherSourceName source={current.source} />
          </span>
        )}
      </h2>
      {current ? (
        <>
          <div className="wx-main">
            <WeatherIcon kind={weatherKind(current.source, current.weather_code)} />
            <div>
              <div className="wx-temp">
                {formatNumber(current.temperature_c, 1)}
                <span className="unit">℃</span>
              </div>
              <div className="muted">{describeWeatherCode(current.source, current.weather_code)}</div>
            </div>
          </div>
          <dl className="kv">
            <div>
              <dt>最高</dt>
              <dd>{formatNumber(today?.temp_max_c, 1)}℃</dd>
            </div>
            <div>
              <dt>最低</dt>
              <dd>{formatNumber(today?.temp_min_c, 1)}℃</dd>
            </div>
            <div>
              <dt>降水</dt>
              <dd>{formatNumber(today?.precip_prob_max)}%</dd>
            </div>
            <div>
              <dt>湿度</dt>
              <dd>{formatNumber(current.humidity_pct)}%</dd>
            </div>
          </dl>
          <p className="foot">{describeWeatherBasis(current.source, current.ts, now)}</p>
        </>
      ) : (
        <p className="muted">まだ取得していません。</p>
      )}
    </section>
  );
}

/** Open-Meteo は、値のそばにリンクを置くことが利用条件（THIRD_PARTY_NOTICES.md） */
function WeatherSourceName({ source }: { source: WeatherSource }) {
  const label = WEATHER_SOURCE_LABELS[source];
  if (source !== 'open_meteo') return label;
  return (
    <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">
      {label}
    </a>
  );
}

/** 今日の体調。顔を押すと記録し、枠のほかの所を押すと体調の画面を開く（FR-0048） */
function TodayConditionCard({
  today,
  autoFilled,
  onOpenHealth,
}: {
  today: DailyCondition | null;
  /** 今日の体調を自動で記録する設定か（FR-0041・FR-0042） */
  autoFilled: boolean;
  onOpenHealth: () => void;
}) {
  const { reload } = useApp();
  const toast = useToast();
  const [saving, setSaving] = useState(false);

  const handleSelect = async (level: ConditionLevel) => {
    setSaving(true);
    try {
      // PUT は全項目の上書きなので、すでにある体温・睡眠・メモも一緒に送る（消さない）。
      // 自動の記録を始めていれば、空の項目はバックエンドが前に記録した値で埋める（FR-0042）
      await api.putCondition(todayIsoDate(), {
        condition: level,
        body_temp_c: today?.body_temp_c ?? null,
        sleep_hours: today?.sleep_hours ?? null,
        memo: today?.memo ?? null,
      });
      toast(
        today
          ? `「${CONDITION_LABELS[level]}」に変更しました`
          : `今日の体調「${CONDITION_LABELS[level]}」を記録しました`,
      );
      reload();
    } catch (error) {
      toast(describeSaveError(error), 'error');
    } finally {
      setSaving(false);
    }
  };

  const unrecordedNote = `顔を押すだけで記録できます。${autoFilled ? '体温・睡眠・メモは、前に記録した値で埋まります。' : ''}`;
  const recordedNote = autoFilled ? '記録しない日は、自動で「普通」になります。' : null;
  const note = today ? recordedNote : unrecordedNote;

  return (
    <section className="card tile">
      <h2 className="card-title">
        今日の体調
        <button type="button" className="tile-link sub" onClick={onOpenHealth}>
          体温・睡眠・メモを更新
          <Icon name="chevron" />
        </button>
      </h2>
      <ConditionFaces
        label="今日の体調"
        selected={today?.condition}
        disabled={saving}
        onSelect={(level) => void handleSelect(level)}
      />
      {note && <p className="foot">{note}</p>}
    </section>
  );
}
