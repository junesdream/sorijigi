"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import { logOut } from "@/lib/auth-calls";
import { loadSession } from "@/lib/load-session";
import { useSession } from "@/lib/session";

const LINK =
  "rounded underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

// Under the language links of the header: who is signed in and the way out, or the way in. Shown
// only once the session is known, and not at all when the API cannot be reached (the pages say so).
export function AccountBar() {
  const t = useTranslations("auth.account");
  const session = useSession();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    void loadSession();
  }, []);

  async function leave() {
    setLeaving(true);
    await logOut();
    setLeaving(false);
    router.replace("/login");
  }

  if (session.status === "signedIn") {
    return (
      <div aria-label={t("label")} role="group" className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-base">
        <span data-testid="account-email" className="max-w-full truncate">
          {session.user.is_demo ? t("demo") : t("signedInAs", { email: session.user.email })}
        </span>
        {!session.user.is_demo && (
          <button type="button" onClick={() => void leave()} disabled={leaving} className={`${LINK} cursor-pointer`}>
            {leaving ? t("loggingOut") : t("logout")}
          </button>
        )}
      </div>
    );
  }
  if (session.status === "signedOut") {
    return (
      <div aria-label={t("label")} role="group" className="flex justify-center gap-x-4 text-base">
        <Link href="/login" className={LINK}>{t("login")}</Link>
        <Link href="/signup" className={LINK}>{t("signup")}</Link>
      </div>
    );
  }
  return null;
}
