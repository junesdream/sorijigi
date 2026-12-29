import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./i18n/request.ts");

// The API behind the /api proxy (docs/design/deploy_plan.md). Set only where the browser should
// reach the API through this site (Vercel): the session cookie is then first-party, which Safari
// needs. Next reads it at BUILD time and writes it into the routes, so a change needs a new
// build. Unset (local development, CI, the e2e tests): no proxy, the browser calls
// NEXT_PUBLIC_API_URL directly.
function backendOrigin(): string | undefined {
  const raw = process.env.BACKEND_URL?.trim();
  if (!raw) return undefined;
  const url = new URL(raw); // throws on a value that is not a URL: better a failed build
  if (url.protocol !== "https:" && url.protocol !== "http:") {
    throw new Error(`BACKEND_URL must be an http(s) URL, not ${url.protocol}`);
  }
  return url.origin;
}

const backend = backendOrigin();

const nextConfig: NextConfig = {
  /* config options here */
  // /api/auth/login -> <BACKEND_URL>/auth/login. After the files and the proxy (the language
  // middleware skips /api, see proxy.ts), so no page of the app can be shadowed by it.
  async rewrites() {
    return backend ? [{ source: "/api/:path*", destination: `${backend}/:path*` }] : [];
  },
  // scripts/dev.sh sets it for a second dev server (one `next dev` per build folder).
  distDir: process.env.NEXT_DIST_DIR || ".next",
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default withNextIntl(nextConfig);
