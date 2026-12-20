"use client";

import { useTranslations } from "next-intl";
import { useEffect, type ReactNode } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { usePathname, useRouter } from "@/i18n/navigation";
import { loadSession, retrySession } from "@/lib/load-session";
import { useSession } from "@/lib/session";

// The pages of user data show their content only to a signed-in person. Everybody else is sent to
// the login, which comes back here afterwards (`next`); `expired` makes the login say that the
// session ended. The session is asked from the API once (GET /auth/me); until the answer is there
// nothing is shown, so a signed-in person never sees anything flash by. Only an API that cannot be
// reached keeps the person here, with a retry. Also rendered only in the browser, so the screens
// inside can read their drafts in the initial state.
export function AuthGate({ children }: { children: ReactNode }) {
  const session = useSession();
  const pathname = usePathname();
  const router = useRouter();
  const t = useTranslations("auth.gate");
  const signedOut = session.status === "signedOut";
  const expired = signedOut && session.expired;

  useEffect(() => {
    void loadSession();
  }, []);
  useEffect(() => {
    if (!signedOut) return;
    const query: Record<string, string> = { next: pathname };
    if (expired) query.expired = "1";
    router.replace({ pathname: "/login", query });
  }, [signedOut, expired, pathname, router]);

  if (session.status === "signedIn") return <>{children}</>;
  if (session.status !== "unreachable") return null; // loading, or on the way to the login

  return (
    <div className="flex w-full max-w-md flex-col gap-4" data-testid="auth-unreachable">
      <Alert variant="destructive">
        <AlertDescription>{t("unreachable")}</AlertDescription>
      </Alert>
      <Button onClick={() => void retrySession()}>{t("retry")}</Button>
    </div>
  );
}
