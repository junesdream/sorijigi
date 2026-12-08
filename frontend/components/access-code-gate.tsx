"use client";

import { useState, useSyncExternalStore, type FormEvent, type ReactNode } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { checkAccessCode, INVALID_CODE_MESSAGE } from "@/lib/check-access-code";
import {
  getAccessCode,
  setAccessCode,
  subscribeAccessCode,
  wasCodeRejected,
} from "@/lib/access-code";
import { Equalizer } from "@/components/equalizer";

// undefined = server render / before hydration: the stored code is not known yet.
function useAccessCode(): string | null | undefined {
  return useSyncExternalStore(subscribeAccessCode, getAccessCode, () => undefined);
}

function useCodeRejected(): boolean {
  return useSyncExternalStore(subscribeAccessCode, wasCodeRejected, () => false);
}

export function AccessCodeGate({ children }: { children: ReactNode }) {
  const code = useAccessCode();
  const rejected = useCodeRejected();
  const [value, setValue] = useState("");
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (code === undefined) return null;
  if (code) return <>{children}</>;

  // The code is asked from the API first (GET /auth/check) and stored only when it is right.
  async function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = value.trim();
    if (!trimmed || checking) return;
    setChecking(true);
    setError(null);
    const result = await checkAccessCode(trimmed);
    setChecking(false);
    if (result.ok) setAccessCode(trimmed);
    else setError(result.message);
  }

  const message = error ?? (rejected ? INVALID_CODE_MESSAGE : null);

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>Access code</CardTitle>
        <CardDescription>
          Enter the access code to use the agent. Don&apos;t have one? Ask the developer for an access
          code.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          {message && (
            <Alert variant="destructive">
              <AlertDescription>{message}</AlertDescription>
            </Alert>
          )}
          <div className="flex flex-col gap-2">
            <Label htmlFor="access-code">Access code</Label>
            <Input
              id="access-code"
              type="password"
              autoComplete="off"
              value={value}
              aria-invalid={message ? true : undefined}
              onChange={(event) => {
                setValue(event.target.value);
                setError(null);
              }}
            />
          </div>
          <Button type="submit" disabled={!value.trim() || checking}>
            {checking ? <><Equalizer size="xs" />Checking…</> : "Continue"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
