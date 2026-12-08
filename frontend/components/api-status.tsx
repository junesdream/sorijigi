"use client";

import { useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { api } from "@/lib/api";

// Says something only when the service cannot be reached: a working service needs no badge, and
// "API: ok" is a developer's word.
export function ApiStatus() {
  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .GET("/health")
      .then(({ data }) => active && setUnreachable(data?.status !== "ok"))
      .catch(() => active && setUnreachable(true));
    return () => {
      active = false;
    };
  }, []);

  if (!unreachable) return null;
  return (
    <Alert variant="destructive" data-testid="api-unreachable">
      <AlertDescription>
        The service is not reachable right now. Try again in a moment.
      </AlertDescription>
    </Alert>
  );
}
