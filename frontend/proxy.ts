import createMiddleware from "next-intl/middleware";

import { routing } from "./i18n/routing";

// Picks the language of a request (URL prefix, then the NEXT_LOCALE cookie, then the browser's
// Accept-Language) and rewrites /history to /en/history for the default language.
export default createMiddleware(routing);

export const config = {
  // Everything except the API, Next's own files and files with an extension (icons, fonts).
  matcher: "/((?!api|trpc|_next|_vercel|.*\\..*).*)",
};
