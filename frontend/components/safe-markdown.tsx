import ReactMarkdown from "react-markdown";

import { safeHttpUrl } from "@/lib/safe-url";

// Text from the model and from policy snapshots is untrusted. Markdown is allowed only for a
// few inline/list elements; raw HTML is dropped, images are not allowed, other elements (headings,
// tables, ...) are unwrapped to their text, and links must be http(s).
const ALLOWED = ["p", "strong", "em", "ul", "ol", "li", "code", "a"];

export function SafeMarkdown({ children }: { children: string }) {
  return (
    <div className="flex flex-col gap-2 break-words [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:pl-5 [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_code]:text-[0.9em]">
      <ReactMarkdown
        skipHtml
        allowedElements={ALLOWED}
        unwrapDisallowed
        urlTransform={(url) => safeHttpUrl(url) ?? ""}
        components={{
          a({ href, children }) {
            return href ? (
              <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
                {children}
              </a>
            ) : (
              <>{children}</>
            );
          },
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
