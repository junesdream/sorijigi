import { useSyncExternalStore } from "react";

import type { components } from "@/lib/api-types";
import { clearAllDrafts, readDraft, writeDraft } from "@/lib/session-draft";

// Who is signed in, as a small store that every component reads (the session itself is an
// httpOnly cookie the page cannot see: only GET /auth/me says whether it is still good).
export type SessionUser = components["schemas"]["UserRead"];

export type SessionState =
  | { status: "loading" } // not asked yet (also what the server render sees)
  | { status: "signedIn"; user: SessionUser }
  | { status: "signedOut"; expired: boolean } // expired: the session ended while in use
  | { status: "unreachable" };

const LOADING: SessionState = { status: "loading" };
const LAST_USER_KEY = "session-user";

let state: SessionState = LOADING;
const listeners = new Set<() => void>();

function set(next: SessionState): void {
  state = next;
  listeners.forEach((listener) => listener());
}

export const getSession = (): SessionState => state;
export const getServerSession = (): SessionState => LOADING;

export function subscribeSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useSession(): SessionState {
  return useSyncExternalStore(subscribeSession, getSession, getServerSession);
}

export function setSignedIn(user: SessionUser): void {
  // The drafts live in the tab (sessionStorage). A different person logging in on the same tab
  // must not find the form of the one before them (logging out clears them too).
  const last = readDraft(LAST_USER_KEY);
  if (typeof last === "string" && last !== user.id) clearAllDrafts();
  writeDraft(LAST_USER_KEY, user.id);
  set({ status: "signedIn", user });
}

// A request was answered with 401: the cookie expired, or the account was switched off.
export function endSession(expired = true): void {
  if (state.status === "signedOut") return;
  set({ status: "signedOut", expired });
}

// The person logged out: nothing they typed stays in the tab.
export function signedOutByChoice(): void {
  clearAllDrafts();
  set({ status: "signedOut", expired: false });
}

export function setUnreachable(): void {
  set({ status: "unreachable" });
}

export function setLoading(): void {
  set(LOADING);
}
