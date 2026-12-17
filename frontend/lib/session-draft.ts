// A draft of what the person typed, kept in sessionStorage: it survives leaving the page, a
// reload and Next dropping an old page from its cache, and it is gone when the tab closes or the
// person logs out. Storage can be blocked or full: then there is just no draft, never an error.
export function readDraft(key: string): unknown {
  try {
    const raw = window.sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as unknown) : null;
  } catch {
    return null;
  }
}

export function writeDraft(key: string, value: unknown): void {
  try {
    window.sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // blocked or full: the draft is a convenience
  }
}

export function clearDraft(key: string): void {
  try {
    window.sessionStorage.removeItem(key);
  } catch {
    // nothing to clear
  }
}

// Everything the tab keeps for the person: used when they log out or somebody else logs in.
export function clearAllDrafts(): void {
  try {
    window.sessionStorage.clear();
  } catch {
    // nothing to clear
  }
}
