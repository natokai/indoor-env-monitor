import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import { useApp } from '../../app/context';
import { useToast } from '../../app/toast';
import { IMPORT_INTERVAL_OPTIONS } from '../../lib/importInterval';
import { describeSaveError } from '../../lib/saveError';

/** センサ情報の取得間隔（FR-0067） */
export function ImportIntervalSection({ saved }: { saved: number }) {
  return (
    <section className="card setting" aria-labelledby="setting-import-interval">
      <h2 id="setting-import-interval">センサ情報の取得間隔</h2>
      <ImportIntervalForm saved={saved} />
    </section>
  );
}

/** saved：保存してある間隔[分] */
export function ImportIntervalForm({ saved }: { saved: number }) {
  const { reload } = useApp();
  const toast = useToast();
  const [minutes, setMinutes] = useState(saved);
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await api.putImportInterval({ interval_min: minutes });
      toast('取得間隔を保存しました');
      reload();
    } catch (error) {
      toast(describeSaveError(error), 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="setting-form" onSubmit={(event) => void handleSubmit(event)}>
      <label className="setting-inline">
        取得間隔
        <select value={minutes} onChange={(event) => setMinutes(Number(event.target.value))}>
          {IMPORT_INTERVAL_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {option}分
            </option>
          ))}
        </select>
      </label>
      <p className="setting-note">
        この間隔で、端末の記録を自動で取得します。画面を閉じていても続きます。PC が止まっていた間の記録は、次に起動したときにまとめて取得します。
      </p>
      <button type="submit" className="btn btn-primary" disabled={minutes === saved || saving}>
        {saving ? '保存中…' : '保存'}
      </button>
    </form>
  );
}
