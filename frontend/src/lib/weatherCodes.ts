/**
 * 天気コード → 日本語の表示とアイコン（DSN-0070）。
 * コードの種類は取得元（source）で決まる。jma：気象庁の天気予報のコード、open_meteo：WMO 天気コード
 */
import type { WeatherSource } from '../api/types';
import { formatRecordTime } from './datetime';
import { JMA_WEATHER_CODES } from './jmaWeatherCodes';

/** 天気のアイコンの種類 */
export type WeatherKind = 'clear' | 'partly' | 'cloudy' | 'fog' | 'rain' | 'snow' | 'thunder';

/** 取得元の名前（画面に出す） */
export const WEATHER_SOURCE_LABELS: Readonly<Record<WeatherSource, string>> = {
  jma: '気象庁',
  open_meteo: 'Open-Meteo',
};

/** WMO 天気コード → 日本語の表示（DSN-0077）。コードは Open-Meteo の説明に従う */
const WMO_WEATHER_LABELS: Readonly<Record<number, string>> = {
  0: '快晴',
  1: '晴れ',
  2: '晴れ時々くもり',
  3: 'くもり',
  45: '霧',
  48: '霧（着氷）',
  51: '弱い霧雨',
  53: '霧雨',
  55: '強い霧雨',
  56: '着氷性の霧雨',
  57: '強い着氷性の霧雨',
  61: '弱い雨',
  63: '雨',
  65: '強い雨',
  66: '着氷性の雨',
  67: '強い着氷性の雨',
  71: '弱い雪',
  73: '雪',
  75: '強い雪',
  77: '霧雪',
  80: '弱いにわか雨',
  81: 'にわか雨',
  82: '激しいにわか雨',
  85: 'にわか雪',
  86: '強いにわか雪',
  95: '雷雨',
  96: '雷雨（ひょう）',
  99: '激しい雷雨（ひょう）',
};

function wmoWeatherKind(code: number): WeatherKind {
  if (code === 3) return 'cloudy';
  if (code <= 1) return 'clear';
  if (code === 2) return 'partly';
  if (code === 45 || code === 48) return 'fog';
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return 'snow';
  if (code >= 95) return 'thunder';
  if (code >= 51) return 'rain';
  return 'cloudy';
}

export function describeWeatherCode(source: WeatherSource, code: number | null | undefined): string {
  if (code == null) return '—';
  const label = source === 'jma' ? JMA_WEATHER_CODES[code]?.[0] : WMO_WEATHER_LABELS[code];
  return label ?? `不明（${code}）`;
}

/**
 * 「外の天気」の値が何かの説明。気象庁のアメダスには天気の観測がないので、天気は予報だと示す（DSN-0072）。
 * Open-Meteo の現在の値は、観測ではなく予報モデルの値。今日の値でなければ日付も出す
 */
export function describeWeatherBasis(source: WeatherSource, ts: string, now: number): string {
  const time = formatRecordTime(Date.parse(ts), now);
  return source === 'jma'
    ? `気温と湿度は ${time} の観測、天気はその日の予報`
    : `${time} の値（予報モデルによる）`;
}

export function weatherKind(source: WeatherSource, code: number | null | undefined): WeatherKind {
  if (code == null) return 'cloudy';
  if (source === 'jma') return JMA_WEATHER_CODES[code]?.[1] ?? 'cloudy';
  return wmoWeatherKind(code);
}
