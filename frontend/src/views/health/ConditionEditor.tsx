import { useState } from 'react';
import { api } from '../../api/client';
import type { ConditionLevel, DailyCondition } from '../../api/types';
import { useApp } from '../../app/context';
import { useToast } from '../../app/toast';
import { ConditionFaces } from '../../components/ConditionFaces';
import { Stepper } from '../../components/Stepper';
import {
  BODY_TEMP_LIMITS,
  CONDITION_LABELS,
  type ConditionDetails,
  hasAnyDetail,
  initialConditionDetails,
  MEMO_MAX_LENGTH,
  SLEEP_HOURS_LIMITS,
  stepValue,
} from '../../lib/conditions';
import { formatIsoDateLong, formatIsoDateNear } from '../../lib/datetime';
import { describeSaveError } from '../../lib/saveError';

/** メモ欄の初めの行数（右下をつまむと、上下に伸び縮みする） */
const MEMO_ROWS = 4;

interface ConditionEditorProps {
  date: string;
  today: string;
  record: DailyCondition | null;
  /** 前に記録した体温・睡眠・メモ（項目ごとに一番近い日の値）。その日の記録がなければ入力欄に入れておく。自動で記録しない日は空 */
  latestBefore: ConditionDetails;
  onBackToToday: () => void;
  /** 伸び縮みさせたメモ欄の高さ（CSS の値。まだ変えていなければ空）。保存や日付の変更で入力欄を作り直しても保つ */
  memoHeight: string;
  onMemoResize: (height: string) => void;
}

/** 1日分の体調の入力（DSN-0085）。顔を押すとすぐに保存する */
export function ConditionEditor({
  date,
  today,
  record,
  latestBefore,
  onBackToToday,
  memoHeight,
  onMemoResize,
}: ConditionEditorProps) {
  const { reload } = useApp();
  const toast = useToast();
  const initial = initialConditionDetails(record, latestBefore);
  // 入力欄の初めの値と同じときに決める（あとで取り直した記録が変わっても、案内を変えない）
  const [carried] = useState(() => record == null && hasAnyDetail(latestBefore));
  const [bodyTemp, setBodyTemp] = useState(initial.body_temp_c);
  const [sleepHours, setSleepHours] = useState(initial.sleep_hours);
  const [memo, setMemo] = useState(initial.memo ?? '');
  const [saving, setSaving] = useState(false);

  // PUT は全項目の上書きなので、画面に出ている値をすべて送る
  const save = async (condition: ConditionLevel, message: string) => {
    setSaving(true);
    try {
      await api.putCondition(date, {
        condition,
        body_temp_c: bodyTemp,
        sleep_hours: sleepHours,
        memo: memo.trim() === '' ? null : memo.trim(),
      });
      toast(message);
      reload();
    } catch (error) {
      toast(describeSaveError(error), 'error');
    } finally {
      setSaving(false);
    }
  };

  const isToday = date === today;
  const dayName = isToday ? '今日' : formatIsoDateNear(date, today);
  const handleFace = (level: ConditionLevel) =>
    void save(
      level,
      record
        ? `${dayName}の体調を「${CONDITION_LABELS[level]}」に変更しました`
        : `${dayName}の体調「${CONDITION_LABELS[level]}」を記録しました`,
    );

  return (
    <section className="card health-editor" aria-labelledby="editor-title">
      <h2 className="card-title" id="editor-title">
        <span>
          {dayName}
          <span className="sub"> {formatIsoDateLong(date)}</span>
        </span>
        {!isToday && (
          <button type="button" className="link" onClick={onBackToToday}>
            今日に戻る
          </button>
        )}
      </h2>
      <ConditionFaces
        label={`${dayName}の体調`}
        selected={record?.condition}
        disabled={saving}
        onSelect={handleFace}
      />
      <div className="fields">
        <Stepper
          label="体温"
          value={bodyTemp}
          unit="℃"
          onStep={(direction) => setBodyTemp((v) => stepValue(v, direction, BODY_TEMP_LIMITS))}
          onClear={() => setBodyTemp(null)}
        />
        <Stepper
          label="睡眠"
          value={sleepHours}
          unit="時間"
          onStep={(direction) => setSleepHours((v) => stepValue(v, direction, SLEEP_HOURS_LIMITS))}
          onClear={() => setSleepHours(null)}
        />
      </div>
      <label className="field memo">
        <span className="field-label">メモ</span>
        <textarea
          rows={MEMO_ROWS}
          maxLength={MEMO_MAX_LENGTH}
          placeholder="気になったことがあれば"
          value={memo}
          style={{ height: memoHeight }}
          onMouseUp={(event) => onMemoResize(event.currentTarget.style.height)}
          onChange={(event) => setMemo(event.target.value)}
        />
      </label>
      <div className="form-actions">
        {!record && (
          <span className="muted">
            {carried
              ? '体温・睡眠・メモに前に記録した値を入れました。体調を選ぶと一緒に保存します'
              : '先に体調を選んでください'}
          </span>
        )}
        <button
          type="button"
          className="btn btn-primary"
          disabled={!record || saving}
          onClick={() => record && void save(record.condition, '保存しました')}
        >
          {saving ? '保存中…' : '保存'}
        </button>
      </div>
    </section>
  );
}
