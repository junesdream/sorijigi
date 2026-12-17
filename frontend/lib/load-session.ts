import { api } from "@/lib/api";
import { endSession, getSession, setLoading, setSignedIn, setUnreachable } from "@/lib/session";

let inflight: Promise<void> | null = null;

// Ask the API who is signed in (GET /auth/me), once per page load: later calls return at once
// when the answer is known. `force` asks again (after a login).
export function loadSession(force = false): Promise<void> {
  const status = getSession().status;
  if (!force && (status === "signedIn" || status === "signedOut")) return Promise.resolve();
  if (inflight) return inflight;
  inflight = (async () => {
    try {
      const { data, response } = await api.GET("/auth/me");
      if (data) setSignedIn(data);
      else if (response.status === 401) endSession(false);
      else setUnreachable();
    } catch {
      setUnreachable();
    } finally {
      inflight = null;
    }
  })();
  return inflight;
}

// "Try again" after the API could not be reached.
export function retrySession(): Promise<void> {
  setLoading();
  return loadSession(true);
}
