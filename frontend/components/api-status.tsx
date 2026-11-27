"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { api } from "@/lib/api";

type Status = "checking" | "ok" | "unreachable";

const LABEL: Record<Status, string> = {
  checking: "API: checking…",
  ok: "API: ok",
  unreachable: "API: unreachable",
};

export function ApiStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    let active = true;
    api
      .GET("/health")
      .then(({ data }) => active && setStatus(data?.status === "ok" ? "ok" : "unreachable"))
      .catch(() => active && setStatus("unreachable"));
    return () => {
      active = false;
    };
  }, []);

  return (
    <Badge variant={status === "unreachable" ? "destructive" : "secondary"}>
      {LABEL[status]}
    </Badge>
  );
}
