import type { ReactNode } from 'react';
import type { ConditionLevel } from '../api/types';
import type { WeatherKind } from '../lib/weatherCodes';

export type IconName =
  | 'overview'
  | 'trends'
  | 'review'
  | 'health'
  | 'settings'
  | 'calendar'
  | 'chevron'
  | 'check'
  | 'wind'
  | 'clock'
  | 'theme'
  | 'alert'
  | 'thermometer'
  | 'drop'
  | 'empty'
  | 'close';

const CALENDAR = (
  <>
    <rect x="3" y="5" width="18" height="16" rx="3" />
    <path d="M3 10h18M8 3v4M16 3v4" />
  </>
);

// trends の折れ線と chevron は Tabler Icons（MIT License）と同じ形。表示は THIRD_PARTY_NOTICES.md
const PATHS: Readonly<Record<IconName, ReactNode>> = {
  overview: (
    <>
      <rect x="3.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="2" />
    </>
  ),
  trends: (
    <>
      <path d="M3 17l6-6 4 4 8-8" />
      <path d="M15 7h6v6" />
    </>
  ),
  review: CALENDAR,
  calendar: CALENDAR,
  health: (
    <path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20z" />
  ),
  settings: (
    <>
      <path d="M3.5 7.5h8M16.5 7.5h4M3.5 16.5h4M12.5 16.5h8" />
      <circle cx="14" cy="7.5" r="2.5" />
      <circle cx="10" cy="16.5" r="2.5" />
    </>
  ),
  chevron: <path d="M9 6l6 6-6 6" />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  wind: (
    <>
      <path d="M3 8h10.5a3 3 0 1 0-3-3" />
      <path d="M3 12h15.5a3 3 0 1 1-3 3" />
      <path d="M3 16h7" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7.5V12l3 2" />
    </>
  ),
  theme: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor" />
    </>
  ),
  alert: (
    <>
      <path d="M12 4l9 16H3z" />
      <path d="M12 10v4M12 17.2v.1" />
    </>
  ),
  thermometer: (
    <>
      <path d="M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0z" />
      <path d="M12 9v7" />
    </>
  ),
  drop: <path d="M12 3.5s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11z" />,
  empty: <circle cx="12" cy="12" r="9.2" strokeDasharray="3 3" />,
  close: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />,
};

interface IconProps {
  name: IconName;
  className?: string;
  strokeWidth?: number;
}

export function Icon({ name, className, strokeWidth = 1.8 }: IconProps) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {PATHS[name]}
    </svg>
  );
}

const MOUTHS: Readonly<Record<ConditionLevel, string>> = {
  good: 'M8 14c1.1 1.5 2.4 2.2 4 2.2s2.9-.7 4-2.2',
  normal: 'M8.5 15.2h7',
  bad: 'M8 16.4c1.1-1.5 2.4-2.2 4-2.2s2.9.7 4 2.2',
};

/** 体調の顔 */
export function FaceIcon({ level, className }: { level: ConditionLevel; className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9.2" />
      <circle cx="9" cy="10" r="1" fill="currentColor" stroke="none" />
      <circle cx="15" cy="10" r="1" fill="currentColor" stroke="none" />
      <path d={MOUTHS[level]} />
    </svg>
  );
}

const SUN = (
  <>
    <circle cx="18" cy="18" r="7.5" className="wx-sun" />
    <path
      d="M18 4v4M18 28v4M4 18h4M28 18h4M8.1 8.1l2.8 2.8M25.1 25.1l2.8 2.8M8.1 27.9l2.8-2.8M25.1 10.9l2.8-2.8"
      className="wx-ray"
      strokeWidth={2.4}
      strokeLinecap="round"
    />
  </>
);
const CLOUD = <path d="M17 42h19a7 7 0 0 0 .6-14 9.5 9.5 0 0 0-18 3A5.6 5.6 0 0 0 17 42z" className="wx-cloud" />;
const BIG_CLOUD = (
  <path d="M12 38h24a8.5 8.5 0 0 0 .7-17A11.5 11.5 0 0 0 15 24.6 6.8 6.8 0 0 0 12 38z" className="wx-cloud" />
);

const WEATHER_ART: Readonly<Record<WeatherKind, ReactNode>> = {
  clear: (
    <g transform="translate(6 6)">
      {SUN}
    </g>
  ),
  partly: (
    <>
      {SUN}
      {CLOUD}
    </>
  ),
  cloudy: BIG_CLOUD,
  fog: (
    <>
      {BIG_CLOUD}
      <path d="M10 42h28M14 46h20" className="wx-ray-muted" strokeWidth={2.4} strokeLinecap="round" />
    </>
  ),
  rain: (
    <g transform="translate(0 -4)">
      {BIG_CLOUD}
      <path d="M17 42l-2 5M25 42l-2 5M33 42l-2 5" className="wx-rain" strokeWidth={2.4} strokeLinecap="round" />
    </g>
  ),
  snow: (
    <g transform="translate(0 -4)">
      {BIG_CLOUD}
      <circle cx="17" cy="45" r="1.8" className="wx-snow" />
      <circle cx="25" cy="47" r="1.8" className="wx-snow" />
      <circle cx="33" cy="45" r="1.8" className="wx-snow" />
    </g>
  ),
  thunder: (
    <g transform="translate(0 -4)">
      {BIG_CLOUD}
      <path d="M25 39l-4 7h5l-3 6" className="wx-bolt" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round" />
    </g>
  ),
};

export function WeatherIcon({ kind }: { kind: WeatherKind }) {
  return (
    <svg className="wx-icon" viewBox="0 0 48 48" fill="none" aria-hidden="true">
      {WEATHER_ART[kind]}
    </svg>
  );
}
