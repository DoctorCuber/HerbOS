export type ClockFormat = "12h" | "24h";

export interface DisplayPreferences {
  clockFormat: ClockFormat;
  reduceMotion: boolean;
}

export const DISPLAY_PREFERENCES_KEY = "herbos_display_preferences_v1";
export const DEFAULT_DISPLAY_PREFERENCES: DisplayPreferences = {
  clockFormat: "24h",
  reduceMotion: false
};

export function readDisplayPreferences(): DisplayPreferences {
  try {
    const raw = localStorage.getItem(DISPLAY_PREFERENCES_KEY);
    if (!raw) return { ...DEFAULT_DISPLAY_PREFERENCES };
    const value = JSON.parse(raw);
    return {
      clockFormat: value?.clockFormat === "12h" ? "12h" : "24h",
      reduceMotion: value?.reduceMotion === true
    };
  } catch {
    return { ...DEFAULT_DISPLAY_PREFERENCES };
  }
}

export function saveDisplayPreferences(value: DisplayPreferences): void {
  try {
    localStorage.setItem(DISPLAY_PREFERENCES_KEY, JSON.stringify(value));
  } catch {
    // The current session still works when storage is unavailable.
  }
}

export function formatHomeClock(date: Date, format: ClockFormat, locale?: string, timeZone?: string): string {
  return date.toLocaleTimeString(locale, {
    hour: format === "12h" ? "numeric" : "2-digit",
    minute: "2-digit",
    hourCycle: format === "12h" ? "h12" : "h23",
    ...(timeZone ? { timeZone } : {})
  });
}

export function formatHomeDate(date: Date, locale?: string, timeZone?: string): string {
  return date.toLocaleDateString(locale, {
    weekday: "short",
    month: "short",
    day: "numeric",
    ...(timeZone ? { timeZone } : {})
  });
}

export function zonedClockParts(date: Date, timeZone?: string): { year: number; month: number; day: number; hour: number; minute: number; offsetHours: number } {
  if (!timeZone) {
    return {
      year: date.getFullYear(),
      month: date.getMonth() + 1,
      day: date.getDate(),
      hour: date.getHours(),
      minute: date.getMinutes(),
      offsetHours: -date.getTimezoneOffset() / 60
    };
  }
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZoneName: "shortOffset"
  }).formatToParts(date);
  const value = (type: Intl.DateTimeFormatPartTypes) => parts.find((part) => part.type === type)?.value || "0";
  const year = Number(value("year"));
  const month = Number(value("month"));
  const day = Number(value("day"));
  const hour = Number(value("hour"));
  const minute = Number(value("minute"));
  const zonedAsUtc = Date.UTC(year, month - 1, day, hour, minute);
  return {
    year,
    month,
    day,
    hour,
    minute,
    offsetHours: (zonedAsUtc - date.getTime()) / 3600000
  };
}
