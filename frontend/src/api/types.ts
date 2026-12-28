/**
 * API の型。schema.d.ts（OpenAPI から生成）に読みやすい名前を付けたもの。
 * schema.d.ts は手で編集せず `npm run generate:api` で作り直す。
 */
import type { components, operations } from './schema';

type Schemas = components['schemas'];

export type IndoorReading = Schemas['IndoorReadingOut'];
export type IndoorSummary = Schemas['IndoorSummaryOut'];
export type MetricSummary = Schemas['MetricSummaryOut'];
export type OutdoorReading = Schemas['OutdoorReadingOut'];
export type OutdoorDifference = Schemas['OutdoorDifferenceOut'];
export type DifferenceSummary = Schemas['DifferenceSummaryOut'];
export type WeatherLatest = Schemas['WeatherLatestOut'];
export type WeatherSource = Schemas['WeatherSource'];
export type DailyCondition = Schemas['DailyConditionOut'];
export type DailyConditionInput = Schemas['DailyConditionIn'];
export type ConditionLevel = Schemas['ConditionLevel'];
export type DeviceImportLog = Schemas['DeviceImportLogOut'];
export type DisplaySettings = Schemas['DisplaySettingsOut'];
export type DevicePairing = Schemas['DevicePairingOut'];
export type DevicePairingErrorCode = Schemas['DevicePairingErrorCode'];
export type ComfortRanges = Schemas['ComfortRangesOut'];
export type ImportInterval = Schemas['ImportInterval'];
export type IndoorCorrection = Schemas['IndoorCorrectionOut'];
export type WeatherPlace = Schemas['WeatherPlaceOut'];
export type WeatherPlaceInput = Schemas['WeatherPlaceIn'];
export type WeatherPlaceErrorCode = Schemas['WeatherPlaceErrorCode'];
export type Bucket = Schemas['Bucket'];

export type IndoorQuery = operations['list_indoor_readings']['parameters']['query'];
export type IndoorSummaryQuery = operations['get_indoor_summary']['parameters']['query'];
export type OutdoorDifferenceQuery = operations['get_outdoor_difference']['parameters']['query'];
export type WeatherQuery = operations['list_weather']['parameters']['query'];
export type ConditionsQuery = operations['list_conditions']['parameters']['query'];
export type DeviceImportsQuery = NonNullable<operations['list_device_imports']['parameters']['query']>;
