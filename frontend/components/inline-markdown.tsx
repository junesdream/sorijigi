import ReactMarkdown from "react-markdown";

// Text from the model is untrusted (see safe-markdown.tsx). One line of it, for a tile: only bold,
// italic and code are kept, everything else (links, lists, raw HTML) is unwrapped to its text.
export function InlineMarkdown({ children }: { children: string }) {
  return (
    <ReactMarkdown
      skipHtml
      allowedElements={["p", "strong", "em", "code"]}
      unwrapDisallowed
      components={{ p: ({ children }) => <>{children}</> }}
    >
      {children}
    </ReactMarkdown>
  );
}
