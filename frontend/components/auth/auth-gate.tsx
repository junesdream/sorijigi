"use client";

import { useTranslations } from "next-intl";
import { useEffect, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Link, usePathname } from "@/i18n/navigation";
import { loadSession, retrySession } from "@/lib/load-session";
import { useSession } from "@/lib/session";

// The pages of user data show their content only to a signed-in person. Everybody else gets this
// card, with the way to the login (and back here afterwards: `next`). The session is asked from
// the API once (GET /auth/me); until the answer is there nothing is shown, so a signed-in person
// never sees the card flash by. Also rendered only in the browser, so the screens inside can read
// their drafts in the initial state.
export function AuthGate({ children }: { children: ReactNode }) {
  const session = useSession();
  const pathname = usePathname();
  const t = useTranslations("auth.gate");

  useEffect(() => {
    void loadSession();
  }, []);

  if (session.status === "loading") return null;
  if (session.status === "signedIn") return <>{children}</>;

  const next = { next: pathname };
  return (
    <Card className="w-full max-w-md" data-testid="auth-gate">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {session.status === "signedOut" && session.expired && (
          <Alert variant="destructive">
            <AlertDescription>{t("expired")}</AlertDescription>
          </Alert>
        )}
        {session.status === "unreachable" ? (
          <>
            <Alert variant="destructive">
              <AlertDescription>{t("unreachable")}</AlertDescription>
            </Alert>
            <Button onClick={() => void retrySession()}>{t("retry")}</Button>
          </>
        ) : (
          <div className="flex flex-wrap gap-3">
            <Button asChild>
              <Link href={{ pathname: "/login", query: next }}>{t("login")}</Link>
            </Button>
            <Button asChild variant="outline">
              <Link href={{ pathname: "/signup", query: next }}>{t("signup")}</Link>
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
