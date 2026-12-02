export type DiffPart = { kind: "same" | "removed" | "added"; text: string };

// The backend writes a word diff as `[-removed words-] {+added words+}` (policy_watch/diff.py).
// Plain text between the marks is unchanged. The parts are rendered as text, never as HTML.
const MARKS = /\[-([\s\S]*?)-\]|\{\+([\s\S]*?)\+\}/g;

export function parseWordDiff(diff: string): DiffPart[] {
  const parts: DiffPart[] = [];
  let last = 0;
  for (const match of diff.matchAll(MARKS)) {
    if (match.index > last) parts.push({ kind: "same", text: diff.slice(last, match.index) });
    if (match[1] !== undefined) parts.push({ kind: "removed", text: match[1] });
    else parts.push({ kind: "added", text: match[2] });
    last = match.index + match[0].length;
  }
  if (last < diff.length) parts.push({ kind: "same", text: diff.slice(last) });
  return parts;
}
