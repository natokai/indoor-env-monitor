import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { ComfortRanges } from '../../api/types';
import { useApp } from '../../app/context';
import { useToast } from '../../app/toast';
import {
  comfortInputRule,
  comfortRangeErrors,
  isSameComfortRanges,
  toComfortDraft,
  toComfortRanges,
  type ComfortField,
} from '../../lib/comfortRanges';
import { METRIC_ORDER, METRICS } from '../../lib/metrics';
import { inputStep } from '../../lib/numberInput';
import { describeSaveError } from '../../lib/saveError';

/** 基準値の設定（FR-0065） */
export function ComfortRangesSection({ saved }: { saved: ComfortRanges }) {
  return (
    <section className="card setting" aria-labelledby="setting-comfort">
      <h2 id="setting-comfort">基準値の設定</h2>
      <ComfortRangesForm saved={saved} />
    </section>
  );
}

/** saved：保存してある基準値 */
export function ComfortRangesForm({ saved }: { saved: ComfortRanges }) {
  const { reload } = useApp();
  const toast = useToast();
  const [draft, setDraft] = useState(() => toComfortDraft(saved));
  const [saving, setSaving] = useState(false);

  const input = toComfortRanges(draft);
  const errors = comfortRangeErrors(draft);
  const changed = input != null && !isSameComfortRanges(input, saved);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!input) return;
    setSaving(true);
    try {
      await api.putComfortRanges(input);
      toast('基準値を保存しました');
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
            <th scope="col">下限</th>
            <th scope="col">上限</th>
          </tr>
        </thead>
        <tbody>
          {METRIC_ORDER.map((key) => {
            const metric = METRICS[key];
            const rule = comfortInputRule(metric);
            const boundInput = (field: ComfortField, name: string) => (
              <>
                <input
                  type="number"
                  aria-label={`${metric.label}の${name}`}
                  aria-invalid={errors.some((error) => error.fields.includes(field))}
                  min={rule.range.min}
                  max={rule.range.max}
                  step={inputStep(rule)}
                  value={draft[field]}
                  onChange={(event) => setDraft((previous) => ({ ...previous, [field]: event.target.value }))}
                />
                {metric.unit}
              </>
            );
            return (
              <tr key={key}>
                <th scope="row">{metric.label}</th>
                <td>{metric.comfort.min ? boundInput(metric.comfort.min, '下限') : '—'}</td>
                <td>{boundInput(metric.comfort.max, '上限')}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {errors.map((error) => (
        <p key={error.message} className="setting-error" role="alert">
          {error.message}
        </p>
      ))}
      <p className="setting-note">上限・下限ちょうどの値は、基準値内とします。過去の記録の判定にも反映します。</p>
      <button type="submit" className="btn btn-primary" disabled={!changed || saving}>
        {saving ? '保存中…' : '保存'}
      </button>
    </form>
  );
}
