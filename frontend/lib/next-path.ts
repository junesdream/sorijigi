// Where to go after the login: the page that asked for it (`?next=`). It is a path of this app
// and nothing else: "//evil.example" or "https://…" would turn the login into an open redirect.
const AUTH_PAGES = ["/login", "/signup"];

export function safeNextPath(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.includes("\\")) return "/";
  const path = next.split(/[?#]/)[0];
  return AUTH_PAGES.includes(path) ? "/" : next;
}
