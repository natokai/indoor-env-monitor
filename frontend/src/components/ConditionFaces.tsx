import type { ConditionLevel } from '../api/types';
import { CONDITION_LABELS, CONDITION_LEVELS } from '../lib/conditions';
import { FaceIcon } from './Icon';

interface ConditionFacesProps {
  label: string;
  selected: ConditionLevel | null | undefined;
  disabled?: boolean;
  onSelect: (level: ConditionLevel) => void;
}

/** 体調の3つの顔。押すとすぐに記録する（FR-0036） */
export function ConditionFaces({ label, selected, disabled, onSelect }: ConditionFacesProps) {
  return (
    <div className="faces" role="group" aria-label={label}>
      {CONDITION_LEVELS.map((level) => (
        <button
          key={level}
          type="button"
          className="face"
          data-level={level}
          aria-pressed={selected === level}
          disabled={disabled}
          onClick={() => onSelect(level)}
        >
          <FaceIcon level={level} />
          {CONDITION_LABELS[level]}
        </button>
      ))}
    </div>
  );
}
