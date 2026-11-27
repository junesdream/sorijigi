"use client";

import { useState, useSyncExternalStore, type FormEvent, type ReactNode } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  getAccessCode,
  setAccessCode,
  subscribeAccessCode,
  wasCodeRejected,
} from "@/lib/access-code";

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

  if (code === undefined) return null;
  if (code) return <>{children}</>;

  function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = value.trim();
    if (trimmed) setAccessCode(trimmed);
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>Access code</CardTitle>
        <CardDescription>Enter the access code to use the agent.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          {rejected && (
            <Alert variant="destructive">
              <AlertDescription>Invalid access code. Please try again.</AlertDescription>
            </Alert>
          )}
          <div className="flex flex-col gap-2">
            <Label htmlFor="access-code">Access code</Label>
            <Input
              id="access-code"
              type="password"
              autoComplete="off"
              value={value}
              onChange={(event) => setValue(event.target.value)}
            />
          </div>
          <Button type="submit" disabled={!value.trim()}>
            Continue
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
