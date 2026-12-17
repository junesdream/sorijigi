import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "@/lib/api-types";
import { endSession } from "@/lib/session";

const apiUrl = process.env.NEXT_PUBLIC_API_URL;
if (!apiUrl) {
  throw new Error("NEXT_PUBLIC_API_URL is not set. Copy frontend/.env.example to .env.local.");
}

export const API_URL = apiUrl;

// A 401 from a route of user data means the session has ended (the cookie expired, or the
// account was switched off): the gate then asks for a new login and says why. The /auth routes
// answer for themselves (a wrong password is a 400, GET /auth/me has its own handling).
const sessionEnded: Middleware = {
  onResponse({ request, response }) {
    if (response.status === 401 && !new URL(request.url).pathname.startsWith("/auth/")) {
      endSession();
    }
    return response;
  },
};

// Typed from lib/api-types.ts (generated: npm run gen:api, never edited by hand). The session
// is a cookie of the API's origin, so every call sends credentials.
export const api = createClient<paths>({ baseUrl: API_URL, credentials: "include" });
api.use(sessionEnded);
