/** 天気の地域と取得元の設定（DSN-0117）の表示 */
import type { WeatherPlace, WeatherPlaceErrorCode, WeatherPlaceInput, WeatherSource } from '../api/types';
import { describeSaveError } from './saveError';

const ERROR_MESSAGES: Readonly<Record<WeatherPlaceErrorCode, string>> = {
  link_required: 'Google マップのリンクを貼ってください',
  unsupported_link: 'Google マップのリンクではありません。Google マップで場所を開き、リンクをコピーし直してください',
  no_coordinates:
    'リンクから場所を読み取れません。パソコンの Google マップで場所を開き、アドレスバーの URL を貼ってください',
  outside_japan: '気象庁の予報がない場所です。日本の市区町村の中を選んでください',
  unavailable: 'この地域の天気を取得できないため、保存しませんでした。時間をおいて、もう一度お試しください',
};

function isErrorCode(value: string): value is WeatherPlaceErrorCode {
  return Object.hasOwn(ERROR_MESSAGES, value);
}

/** 地域を変えられなかった理由。API は理由のコードを detail（ApiError の message）で返す */
export function describePlaceError(error: unknown): string {
  const reason = error instanceof Error ? error.message : String(error);
  return isErrorCode(reason) ? ERROR_MESSAGES[reason] : describeSaveError(error);
}

/** 場所の名前（例：「東京都千代田区」） */
export function describePlace(place: WeatherPlace | null): string {
  if (!place) return '未設定';
  const name = place.name ?? place.area_name;
  if (name) return name;
  // リンクを残さない版で設定した地域には、名前もリンクもない
  return place.map_url ? '地名を確認できませんでした' : '地名が未確認です。リンクを貼って保存してください';
}

/** 気象庁の予報の区域と観測の地点（ほかの取得元では null） */
export function describeForecastArea(place: WeatherPlace | null): string | null {
  if (!place?.area_name || !place.station_name) return null;
  return `予報：${place.area_name} ／ 観測：${place.station_name}`;
}

/** 保存する内容。変えたところがなければ null（リンクは、調べ直すときだけ送る） */
export function toPlaceInput(
  place: WeatherPlace | null,
  source: WeatherSource,
  linkText: string,
): WeatherPlaceInput | null {
  const link = linkText.trim();
  const needsLookup = link !== '' && (link !== place?.map_url || place.name == null);
  if (needsLookup) return { source, map_url: link };
  return place && place.source !== source ? { source, map_url: null } : null;
}
