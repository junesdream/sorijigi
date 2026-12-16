// FastAPI "detail" is a string (our errors) or a list of validation items (422 from Pydantic).
export function detailText(error: unknown, fallback: string): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item: { msg?: string }) => (item.msg ? [item.msg] : []));
    return messages.join("; ") || fallback;
  }
  return fallback;
}
