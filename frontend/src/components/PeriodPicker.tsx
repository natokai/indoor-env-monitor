import { PERIOD_ORDER, PERIODS, type Period, type PeriodConfig } from '../lib/period';
import { Segmented } from './Segmented';
import { SelectMenu } from './SelectMenu';

const optionsOf = (group: PeriodConfig['group']) =>
  PERIOD_ORDER.filter((key) => PERIODS[key].group === group).map((key) => ({
    value: key,
    label: PERIODS[key].label,
  }));
const PRIMARY_OPTIONS = optionsOf('primary');
const LONG_OPTIONS = optionsOf('long');

/** プルダウンで長い期間を選んでいないときの表示 */
const LONG_PLACEHOLDER = '長期間';

interface PeriodPickerProps {
  value: Period;
  onChange: (value: Period) => void;
}

/**
 * 推移の期間の切り替え（DSN-0087）。よく使う期間はボタン、
 * 使う頻度の低い長い期間（6か月・1年・5年・10年）は「長期間」のプルダウンにまとめる
 */
export function PeriodPicker({ value, onChange }: PeriodPickerProps) {
  return (
    <div className="period-picker">
      <Segmented label="期間" options={PRIMARY_OPTIONS} value={value} onChange={onChange} />
      <SelectMenu
        label="長い期間"
        options={LONG_OPTIONS}
        value={PERIODS[value].group === 'long' ? value : null}
        placeholder={LONG_PLACEHOLDER}
        onChange={onChange}
      />
    </div>
  );
}
