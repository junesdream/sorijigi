"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { Equalizer } from "@/components/equalizer";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Link, useRouter } from "@/i18n/navigation";
import { AUTH_LIMITS } from "@/lib/api-limits";
import { useProblemText, type ApiProblem } from "@/lib/api-problem";
import { signUp } from "@/lib/auth-calls";
import { loadSession } from "@/lib/load-session";
import { safeNextPath } from "@/lib/next-path";
import { useSession } from "@/lib/session";

export function SignupForm() {
  const t = useTranslations("auth.signup");
  const v = useTranslations("auth.validation");
  const problemText = useProblemText();
  const router = useRouter();
  const next = safeNextPath(useSearchParams().get("next"));
  const session = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);

  useEffect(() => {
    void loadSession();
  }, []);
  useEffect(() => {
    if (session.status === "signedIn") router.replace(next);
  }, [session.status, router, next]);

  // The limits come from the API's schema (lib/api-limits.ts), so the form cannot drift from it.
  const { passwordMin: min, passwordMax: max } = AUTH_LIMITS;
  const passwordProblem =
    password && password.length < min ? v("passwordShort", { min })
    : password.length > max ? v("passwordLong", { max })
    : null;
  const ready = email.trim() && password.length >= min && !passwordProblem && inviteCode.trim();

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !ready) return;
    setBusy(true);
    setProblem(null);
    const result = await signUp(email.trim(), password, inviteCode.trim());
    setBusy(false);
    if (!result.ok) setProblem(result.problem);
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          {problem && (
            <Alert variant="destructive" role="alert" data-testid="auth-problem">
              <AlertDescription>{problemText(problem)}</AlertDescription>
            </Alert>
          )}
          <div className="flex flex-col gap-2">
            <Label htmlFor="email">{t("email")}</Label>
            <Input
              id="email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="password">{t("password")}</Label>
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              required
              minLength={min}
              maxLength={max}
              value={password}
              aria-invalid={passwordProblem ? true : undefined}
              aria-describedby="password-hint"
              onChange={(event) => setPassword(event.target.value)}
            />
            <p id="password-hint" className="text-base text-muted-foreground">
              {passwordProblem ?? t("passwordHint", { min, max })}
            </p>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="invite-code">{t("inviteCode")}</Label>
            <Input
              id="invite-code"
              type="password"
              autoComplete="off"
              required
              value={inviteCode}
              aria-describedby="invite-hint"
              onChange={(event) => setInviteCode(event.target.value)}
            />
            <p id="invite-hint" className="text-base text-muted-foreground">{t("inviteHint")}</p>
          </div>
          <Button type="submit" disabled={busy || !ready}>
            {busy ? <><Equalizer size="xs" />{t("submitting")}</> : t("submit")}
          </Button>
          <p className="text-base text-muted-foreground">
            {t("haveAccount")}{" "}
            <Link
              href={{ pathname: "/login", query: next === "/" ? undefined : { next } }}
              className="text-neon-cyan underline underline-offset-4"
            >
              {t("toLogin")}
            </Link>
          </p>
        </form>
      </CardContent>
    </Card>
  );
}
