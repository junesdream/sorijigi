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
import { useProblemText, type ApiProblem } from "@/lib/api-problem";
import { logIn } from "@/lib/auth-calls";
import { loadSession } from "@/lib/load-session";
import { safeNextPath } from "@/lib/next-path";
import { useSession } from "@/lib/session";

export function LoginForm() {
  const t = useTranslations("auth.login");
  const problemText = useProblemText();
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const expired = params.get("expired") === "1"; // sent here by the gate: the session ended
  const session = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);

  // Somebody who is signed in already has nothing to do here (also right after a login).
  useEffect(() => {
    void loadSession();
  }, []);
  useEffect(() => {
    if (session.status === "signedIn") router.replace(next);
  }, [session.status, router, next]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !email.trim() || !password) return;
    setBusy(true);
    setProblem(null);
    const result = await logIn(email.trim(), password);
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
          {expired && !problem && (
            <Alert variant="destructive" data-testid="session-expired">
              <AlertDescription>{t("expired")}</AlertDescription>
            </Alert>
          )}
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
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </div>
          <Button type="submit" disabled={busy || !email.trim() || !password}>
            {busy ? <><Equalizer size="xs" />{t("submitting")}</> : t("submit")}
          </Button>
          <p className="text-base text-muted-foreground">
            {t("noAccount")}{" "}
            <Link
              href={{ pathname: "/signup", query: next === "/" ? undefined : { next } }}
              className="text-neon-cyan underline underline-offset-4"
            >
              {t("toSignup")}
            </Link>
          </p>
        </form>
      </CardContent>
    </Card>
  );
}
