// The access code lives in sessionStorage: gone when the tab closes, never in the bundle.
// Every function is safe to call during SSR (no window) and when storage is blocked.

const KEY = "access-code";
const REJECTED_KEY = "access-code-rejected";
const CHANGE_EVENT = "access-code-change";

export function getAccessCode(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(KEY);
  } catch {
    return null;
  }
}

function notify(): void {
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

// True after the API refused the stored code (401); reset when a new code is entered.
export function wasCodeRejected(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.sessionStorage.getItem(REJECTED_KEY) === "1";
  } catch {
    return false;
  }
}

export function setAccessCode(code: string): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(REJECTED_KEY);
    window.sessionStorage.setItem(KEY, code);
  } catch {
    return;
  }
  notify();
}

export function clearAccessCode(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(KEY);
  } catch {
    return;
  }
  notify();
}

// The API answered 401: forget the code and remember why, so the gate can say so.
export function rejectAccessCode(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(REJECTED_KEY, "1");
  } catch {
    // Without storage the gate still reappears, just without the message.
  }
  clearAccessCode();
}

// For useSyncExternalStore: called when the code is set or cleared (also from another tab).
export function subscribeAccessCode(onChange: () => void): () => void {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}
