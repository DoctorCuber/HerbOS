/** Same-origin on the TV (port 8765) and on the Vite preview proxy. */
export function herbosBackendBase(): string {
  if (typeof window === "undefined" || !window.location?.host) {
    return "http://127.0.0.1:8765";
  }
  return window.location.origin;
}

export function herbosBackendWsUrl(): string {
  if (typeof window === "undefined" || !window.location?.host) {
    return "ws://127.0.0.1:8765/ws";
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws`;
}

/** Vite preview has no TV app switcher; open web apps in the browser instead. */
export function isHostedPreview(): boolean {
  if (typeof window === "undefined") return false;
  return window.location.port === "5173" || window.location.port === "4173";
}
