/** バックエンド（/api）の呼び出し（DSN-0017）。見本モードでは、見本の API を呼ぶ（DSN-0111）。 */
import { apiPath } from '../sample';
import type {
  ComfortRanges,
  ConditionsQuery,
  DailyCondition,
  DailyConditionInput,
  DeviceImportLog,
  DeviceImportsQuery,
  DevicePairing,
  DisplaySettings,
  ImportInterval,
  IndoorCorrection,
  IndoorQuery,
  IndoorReading,
  IndoorSummary,
  IndoorSummaryQuery,
  OutdoorDifference,
  OutdoorDifferenceQuery,
  OutdoorReading,
  WeatherLatest,
  WeatherPlace,
  WeatherPlaceInput,
  WeatherQuery,
} from './types';

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

type QueryParams = Record<string, string | undefined>;

interface RequestOptions {
  query?: QueryParams;
  body?: unknown;
  signal?: AbortSignal;
}

function toQuery(query: Record<string, string | number | null | undefined>): QueryParams {
  return Object.fromEntries(
    Object.entries(query).map(([key, value]) => [key, value == null ? undefined : String(value)]),
  );
}

function buildUrl(path: string, query?: QueryParams): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) params.set(key, value);
  }
  return `${path}?${params.toString()}`;
}

async function readErrorDetail(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === 'object' && 'detail' in body) {
      const { detail } = body;
      return typeof detail === 'string' ? detail : JSON.stringify(detail);
    }
  } catch {
    // JSON でない応答は、ステータス文字列を使う
  }
  return response.statusText || `HTTP ${response.status}`;
}

async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const { query, body, signal } = options;
  const response = await fetch(buildUrl(apiPath(path), query), {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorDetail(response));
  }
  return (await response.json()) as T;
}

export const api = {
  getDisplaySettings: (signal?: AbortSignal) =>
    request<DisplaySettings>('GET', '/api/settings', { signal }),

  putWeatherPlace: (input: WeatherPlaceInput) =>
    request<WeatherPlace>('PUT', '/api/settings/weather', { body: input }),

  putIndoorCorrection: (correction: IndoorCorrection) =>
    request<IndoorCorrection>('PUT', '/api/settings/indoor-correction', { body: correction }),

  putComfortRanges: (ranges: ComfortRanges) =>
    request<ComfortRanges>('PUT', '/api/settings/comfort-ranges', { body: ranges }),

  putImportInterval: (interval: ImportInterval) =>
    request<ImportInterval>('PUT', '/api/settings/import-interval', { body: interval }),

  getLatestIndoorReading: (signal?: AbortSignal) =>
    request<IndoorReading | null>('GET', '/api/indoor/latest', { signal }),

  /** 端末が測ったままの最新の値（補正する前） */
  getLatestMeasuredReading: (signal?: AbortSignal) =>
    request<IndoorReading | null>('GET', '/api/indoor/latest/measured', { signal }),

  listIndoorReadings: (query: IndoorQuery, signal?: AbortSignal) =>
    request<IndoorReading[]>('GET', '/api/indoor', { query, signal }),

  getIndoorSummary: (query: IndoorSummaryQuery, signal?: AbortSignal) =>
    request<IndoorSummary>('GET', '/api/indoor/summary', { query, signal }),

  getOutdoorDifference: (query: OutdoorDifferenceQuery, signal?: AbortSignal) =>
    request<OutdoorDifference>('GET', '/api/indoor/outdoor-difference', { query, signal }),

  getLatestWeather: (signal?: AbortSignal) =>
    request<WeatherLatest>('GET', '/api/weather/latest', { signal }),

  listWeather: (query: WeatherQuery, signal?: AbortSignal) =>
    request<OutdoorReading[]>('GET', '/api/weather', { query, signal }),

  listConditions: (query: ConditionsQuery, signal?: AbortSignal) =>
    request<DailyCondition[]>('GET', '/api/conditions', { query, signal }),

  putCondition: (date: string, input: DailyConditionInput) =>
    request<DailyCondition>('PUT', `/api/conditions/${encodeURIComponent(date)}`, {
      body: input,
    }),

  /** 端末に鍵を設定する。できなければ、ApiError の message に理由の値が入る */
  pairDevice: () => request<DevicePairing>('POST', '/api/device/pairing'),

  listDeviceImports: (query: DeviceImportsQuery, signal?: AbortSignal) =>
    request<DeviceImportLog[]>('GET', '/api/device/imports', { query: toQuery(query), signal }),
};
