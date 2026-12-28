import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { WeatherPlace, WeatherSource } from '../../api/types';
import { useApp } from '../../app/context';
import { useToast } from '../../app/toast';
import { WEATHER_SOURCE_LABELS } from '../../lib/weatherCodes';
import { describeForecastArea, describePlace, describePlaceError, toPlaceInput } from '../../lib/weatherPlace';

const SOURCES: readonly WeatherSource[] = ['jma', 'open_meteo'];

/** 地域（FR-0031、FR-0033）：場所の名前・地図のリンク・天気の取得元 */
export function WeatherPlaceSection({ place }: { place: WeatherPlace | null }) {
  const { reload, sample } = useApp();
  const toast = useToast();
  const [source, setSource] = useState<WeatherSource>(place?.source ?? 'jma');
  const [link, setLink] = useState(place?.map_url ?? '');
  const [saving, setSaving] = useState(false);

  const input = toPlaceInput(place, source, link);
  const forecastArea = describeForecastArea(place);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!input) return;
    setSaving(true);
    try {
      const saved = await api.putWeatherPlace(input);
      setLink(saved.map_url ?? '');
      toast('地域を保存しました');
      reload();
    } catch (error) {
      toast(describePlaceError(error), 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="card setting" aria-labelledby="setting-place">
      <h2 id="setting-place">地域</h2>
      <form className="setting-form" onSubmit={(event) => void handleSubmit(event)}>
        <div>
          <p className="setting-place">{describePlace(place)}</p>
          {forecastArea && <p className="setting-note">{forecastArea}</p>}
        </div>
        <div className="setting-link">
          <label htmlFor="setting-link">Google マップのリンク</label>
          <input
            id="setting-link"
            type="text"
            autoComplete="off"
            spellCheck={false}
            aria-describedby="setting-link-note"
            disabled={sample}
            value={link}
            onChange={(event) => setLink(event.target.value)}
          />
          <p id="setting-link-note" className="setting-note">
            {sample
              ? '見本では、地域を変えられません（天気の取得元に通信しないため）。'
              : '地域の中の場所を開き、アドレスバーの URL か「共有」のリンクを貼ります。市役所や駅でもかまいません。'}
          </p>
        </div>
        <fieldset className="setting-choices" disabled={sample}>
          <legend>天気の取得元</legend>
          {SOURCES.map((value) => (
            <label key={value}>
              <input
                type="radio"
                name="weather-source"
                value={value}
                checked={value === source}
                onChange={() => setSource(value)}
              />
              {WEATHER_SOURCE_LABELS[value]}
            </label>
          ))}
        </fieldset>
        <button type="submit" className="btn btn-primary" disabled={!input || saving}>
          {saving ? '確認中…' : '保存'}
        </button>
      </form>
    </section>
  );
}
