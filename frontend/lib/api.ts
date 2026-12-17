import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "@/lib/api-types";
import { endSession } from "@/lib/session";

const apiUrl = process.env.NEXT_PUBLIC_API_URL;
if (!apiUrl) {
  throw new Error("NEXT_PUBLIC_API_URL is not set. Copy frontend/.env.example to .env.local.");
}

// "/api" (production on Vercel) is the proxy of next.config.ts: same origin, so the session cookie
// is first-party. The browser resolves it to an absolute URL here, because `new Request("/api/x")`
// only works in a browser (a server render would throw); an absolute URL (local) is used as is.
const isProxy = apiUrl.startsWith("/");
export const API_URL =
  isProxy && typeof window !== "undefined" ? window.location.origin + apiUrl : apiUrl;

// The path in front of every route: "/api", or "" for http://localhost:8000.
const API_BASE_PATH = (isProxy ? apiUrl : new URL(apiUrl).pathname).replace(/\/+$/, "");

// A 401 from a route of user data means the session has ended (the cookie expired, or the
// account was switched off): the gate then asks for a new login and says why. The /auth routes
// answer for themselves (a wrong password is a 400, GET /auth/me has its own handling).
const sessionEnded: Middleware = {
  onResponse({ request, response }) {
    const route = new URL(request.url).pathname.slice(API_BASE_PATH.length);
    if (response.status === 401 && !route.startsWith("/auth/")) {
      endSession();
    }
    return response;
  },
};

// Typed from lib/api-types.ts (generated: npm run gen:api, never edited by hand). The session
// is a cookie of the API's origin, so every call sends credentials.
export const api = createClient<paths>({ baseUrl: API_URL, credentials: "include" });
api.use(sessionEnded);
