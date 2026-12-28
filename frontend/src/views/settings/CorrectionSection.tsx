import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { IndoorCorrection, IndoorReading } from '../../api/types';
import { useApp } from '../../app/context';
import { useToast } from '../../app/toast';
import { POLL_INTERVAL_MS } from '../../config';
import { usePolling } from '../../hooks/usePolling';
import {
  correctedValue,
  CORRECTION_RULES,
  correctionErrors,
  isSameCorrection,
  toCorrection,
  toDraft,
} from '../../lib/correction';
import { formatDateTime } from '../../lib/datetime';
import { formatNumber } from '../../lib/format';
import { METRIC_ORDER, METRICS, type MetricKey } from '../../lib/metrics';
import { inputStep } from '../../lib/numberInput';
import { describeSaveError } from '../../lib/saveError';

/** 測定値の補正（FR-0063） */
export function CorrectionSection({ correction }: { correction: IndoorCorrection }) {
  const { dataVersion } = useApp();
  const { data: measured } = usePolling(api.getLatestMeasuredReading, POLL_INTERVAL_MS, dataVersion);
  return (
    <section className="card setting" aria-labelledby="setting-correction">
      <h2 id="setting-correction">測定値の補正</h2>
      <CorrectionForm correction={correction} measured={measured ?? null} />
    </section>
  );
}

interface CorrectionFormProps {
  /** 保存してある補正 */
  correction: IndoorCorrection;
  /** 端末が測ったままの最新の値 */
  measured: IndoorReading | null;
}

export function CorrectionForm({ correction, measured }: CorrectionFormProps) {
  const { reload } = useApp();
  const toast = useToast();
  const [draft, setDraft] = useState(() => toDraft(correction));
  const [saving, setSaving] = useState(false);

  const input = toCorrection(draft);
  const errors = correctionErrors(draft);
  const changed = input != null && !isSameCorrection(input, correction);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!input) return;
    setSaving(true);
    try {
      await api.putIndoorCorrection(input);
      toast('測定値の補正を保存しました');
      reload();
    } catch (error) {
      toast(describeSaveError(error), 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="setting-form" onSubmit={(event) => void handleSubmit(event)}>
      <table className="setting-table">
        <thead>
          <tr>
            <th scope="col">項目</th>
            <th scope="col">端末の値</th>
            <th scope="col">補正</th>
            <th scope="col">補正後</th>
          </tr>
        </thead>
        <tbody>
          {METRIC_ORDER.map((metric) => (
            <CorrectionRow
              key={metric}
              metric={metric}
              measured={measured && METRICS[metric].indoor(measured)}
              text={draft[metric]}
              invalid={errors.some((error) => error.metric === metric)}
              onChange={(text) => setDraft((previous) => ({ ...previous, [metric]: text }))}
            />
          ))}
        </tbody>
      </table>
      {errors.map((error) => (
        <p key={error.metric} className="setting-error" role="alert">
          {error.message}
        </p>
      ))}
      <p className="setting-note">
        {measured && `端末の値は、${formatDateTime(Date.parse(measured.ts))} の記録です。`}
        補正は、過去の記録の表示にも反映します。0 に戻すと、元の値に戻ります。
      </p>
      <button type="submit" className="btn btn-primary" disabled={!changed || saving}>
        {saving ? '保存中…' : '保存'}
      </button>
    </form>
  );
}

interface CorrectionRowProps {
  metric: MetricKey;
  measured: number | null;
  text: string;
  invalid: boolean;
  onChange: (text: string) => void;
}

function CorrectionRow({ metric, measured, text, invalid, onChange }: CorrectionRowProps) {
  const { label, unit, digits } = METRICS[metric];
  const rule = CORRECTION_RULES[metric];
  const show = (value: number | null) => (value == null ? '—' : `${formatNumber(value, digits)}${unit}`);
  return (
    <tr>
      <th scope="row">{label}</th>
      <td>{show(measured)}</td>
      <td>
        <input
          type="number"
          aria-label={`${label}の補正`}
          aria-invalid={invalid}
          min={rule.range.min}
          max={rule.range.max}
          step={inputStep(rule)}
          value={text}
          onChange={(event) => onChange(event.target.value)}
        />
        {unit}
      </td>
      <td className="corrected">{show(correctedValue(metric, measured, text))}</td>
    </tr>
  );
}
