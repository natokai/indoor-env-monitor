interface SelectMenuProps<T extends string> {
  label: string;
  options: readonly { value: T; label: string }[];
  /** 選んでいる項目（なければ null で、placeholder を出す） */
  value: T | null;
  placeholder?: string;
  onChange: (value: T) => void;
}

/** プルダウン（期間・集計の種類など）。切り替えボタン（Segmented）と同じ見た目にする */
export function SelectMenu<T extends string>({ label, options, value, placeholder, onChange }: SelectMenuProps<T>) {
  return (
    <span className={`seg seg-select${value == null ? '' : ' is-active'}`}>
      <select
        aria-label={label}
        value={value ?? ''}
        onChange={(event) => {
          const next = options.find((option) => option.value === event.target.value);
          if (next) onChange(next.value);
        }}
      >
        {value == null && (
          <option value="" disabled hidden>
            {placeholder}
          </option>
        )}
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </span>
  );
}
