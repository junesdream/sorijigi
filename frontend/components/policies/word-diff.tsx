import { parseWordDiff } from "@/lib/word-diff";

// The word diff of a changed passage. Removed and added words differ by color and by
// strikethrough/underline (not by color alone), and by an sr-only label for screen readers.
export function WordDiff({ diff }: { diff: string }) {
  return (
    <p className="text-base leading-relaxed break-words" data-testid="word-diff">
      {parseWordDiff(diff).map((part, i) => {
        if (part.kind === "removed") {
          return (
            <del key={i} className="rounded bg-destructive/10 px-0.5 text-destructive">
              <span className="sr-only">[removed: </span>
              {part.text}
              <span className="sr-only">]</span>
            </del>
          );
        }
        if (part.kind === "added") {
          return (
            <ins key={i} className="rounded bg-emerald-500/15 px-0.5 text-emerald-700 dark:text-emerald-400">
              <span className="sr-only">[added: </span>
              {part.text}
              <span className="sr-only">]</span>
            </ins>
          );
        }
        return <span key={i}>{part.text}</span>;
      })}
    </p>
  );
}
