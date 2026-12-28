import { formatNumber } from '../lib/format';

interface StepperProps {
  label: string;
  value: number | null;
  unit: string;
  onStep: (direction: 1 | -1) => void;
  onClear: () => void;
}

/** 体温・睡眠時間の増減ボタン（DSN-0085）。未入力は「—」 */
export function Stepper({ label, value, unit, onStep, onClear }: StepperProps) {
  return (
    <div className="field">
      <span className="field-label">{label}</span>
      <div className="stepper">
        <button type="button" aria-label={`${label}を減らす`} onClick={() => onStep(-1)}>
          −
        </button>
        <output aria-live="polite">
          {value == null ? '—' : `${formatNumber(value, 1)}${unit}`}
        </output>
        <button type="button" aria-label={`${label}を増やす`} onClick={() => onStep(1)}>
          ＋
        </button>
        <button
          type="button"
          className="link clear"
          onClick={onClear}
          disabled={value == null}
          aria-label={`${label}を消す`}
        >
          消す
        </button>
      </div>
    </div>
  );
}
