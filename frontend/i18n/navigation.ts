import { createNavigation } from "next-intl/navigation";

import { routing } from "./routing";

// Locale-aware Link, useRouter, usePathname and redirect: use these instead of next/link and
// next/navigation for internal links, so a page keeps its language (/de/history).
export const { Link, redirect, usePathname, useRouter, getPathname } = createNavigation(routing);
