import createClient, { type Middleware } from "openapi-fetch";

import { getAccessCode, rejectAccessCode } from "@/lib/access-code";
import type { paths } from "@/lib/api-types";

const apiUrl = process.env.NEXT_PUBLIC_API_URL;
if (!apiUrl) {
  throw new Error("NEXT_PUBLIC_API_URL is not set. Copy frontend/.env.example to .env.local.");
}

export const API_URL = apiUrl;
export const ACCESS_CODE_HEADER = "X-Access-Code";

// Adds the access code to every request. A 401 means the code is wrong or was changed:
// forget it and flag it, so the gate asks for a new one and says why.
const accessCode: Middleware = {
  onRequest({ request }) {
    const code = getAccessCode();
    if (code) request.headers.set(ACCESS_CODE_HEADER, code);
    return request;
  },
  onResponse({ response }) {
    if (response.status === 401) rejectAccessCode();
    return response;
  },
};

// Typed from lib/api-types.ts (generated: npm run gen:api, never edited by hand).
export const api = createClient<paths>({ baseUrl: API_URL });
api.use(accessCode);
