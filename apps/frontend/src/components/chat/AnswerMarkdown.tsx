"use client";

import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const CITE_PREFIX = "#zeus-cite-";

/**
 * Turn inline citation markers `[^c1]` into markdown links the renderer understands.
 * Unknown/pending ids become a pending marker while streaming and disappear when done.
 */
export function withCitationLinks(
  text: string,
  numberOf: (id: string) => number | undefined,
  streaming: boolean,
): string {
  return text.replace(/\[\^([\w-]+)\]/g, (_m, id: string) => {
    const n = numberOf(id);
    if (n) return `[${n}](${CITE_PREFIX}${n})`;
    return streaming ? `[·](${CITE_PREFIX}pending)` : "";
  });
}

/**
 * Safe markdown for AI answers: GFM (lists, bold, tables), no raw HTML (react-markdown
 * ignores it by default), no images, external links open in a new tab, and citation
 * links render as numbered superscripts that jump to the Sources list.
 */
export function AnswerMarkdown({
  text,
  anchorBase,
}: {
  text: string;
  anchorBase: string;
}) {
  const components: Components = {
    a({ href, children }) {
      if (href?.startsWith(CITE_PREFIX)) {
        const n = href.slice(CITE_PREFIX.length);
        if (n === "pending")
          return (
            <sup className="px-0.5 text-soft">
              <span aria-hidden="true">[·]</span>
              <span className="sr-only">(source loading)</span>
            </sup>
          );
        return (
          <sup>
            <a href={`#${anchorBase}-cite-${n}`} className="px-0.5 text-accent underline" aria-label={`Source ${n}`}>
              [{n}]
            </a>
          </sup>
        );
      }
      const safe = href && /^https?:\/\//i.test(href) ? href : undefined;
      return safe ? (
        <a href={safe} target="_blank" rel="noopener noreferrer" className="text-accent underline">
          {children}
          <span className="sr-only"> (opens in a new tab)</span>
        </a>
      ) : (
        <span>{children}</span>
      );
    },
    img: () => null,
    h1: ({ children }) => <h3 className="mt-4 mb-1 text-lg font-semibold">{children}</h3>,
    h2: ({ children }) => <h3 className="mt-4 mb-1 text-lg font-semibold">{children}</h3>,
    h3: ({ children }) => <h4 className="mt-3 mb-1 font-semibold">{children}</h4>,
    h4: ({ children }) => <h4 className="mt-3 mb-1 font-semibold">{children}</h4>,
    p: ({ children }) => <p className="my-2">{children}</p>,
    ul: ({ children }) => <ul className="my-2 list-disc space-y-1 pl-5">{children}</ul>,
    ol: ({ children }) => <ol className="my-2 list-decimal space-y-1 pl-5">{children}</ol>,
    li: ({ children }) => <li className="pl-0.5">{children}</li>,
    strong: ({ children }) => <strong className="font-semibold text-ink">{children}</strong>,
    blockquote: ({ children }) => (
      <blockquote className="my-2 border-l-4 border-gold pl-3 text-soft">{children}</blockquote>
    ),
    table: ({ children }) => (
      <div className="my-3 overflow-x-auto" tabIndex={0} role="region" aria-label="Table">
        <table className="w-full border-collapse text-sm">{children}</table>
      </div>
    ),
    th: ({ children }) => <th className="border-b border-line px-2 py-1 text-left font-semibold">{children}</th>,
    td: ({ children }) => <td className="border-b border-line px-2 py-1 align-top">{children}</td>,
    code: ({ children }) => <code className="rounded bg-paper px-1 py-0.5 text-[0.9em]">{children}</code>,
  };
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components} skipHtml>
      {text}
    </ReactMarkdown>
  );
}
