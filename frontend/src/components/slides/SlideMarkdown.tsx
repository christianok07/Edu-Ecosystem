import type { ReactNode } from "react";

interface SlideMarkdownProps {
  content: string;
}

function renderInline(text: string): ReactNode[] {
  const tokenPattern = /(\$[^$\n]+\$|`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;
  const nodes: ReactNode[] = [];
  let previousIndex = 0;

  for (const match of text.matchAll(tokenPattern)) {
    const token = match[0];
    const index = match.index ?? 0;
    if (index > previousIndex) nodes.push(text.slice(previousIndex, index));

    if (token.startsWith("$")) {
      nodes.push(
        <span
          className="rounded bg-indigo-50 px-1 font-mono text-[0.95em] text-indigo-950"
          key={`${index}-math`}
        >
          {token.slice(1, -1)}
        </span>
      );
    } else if (token.startsWith("`")) {
      nodes.push(
        <code
          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[0.9em] text-slate-800"
          key={`${index}-code`}
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("**")) {
      nodes.push(
        <strong className="font-semibold text-slate-900" key={`${index}-strong`}>
          {token.slice(2, -2)}
        </strong>
      );
    } else {
      nodes.push(
        <em className="italic" key={`${index}-em`}>
          {token.slice(1, -1)}
        </em>
      );
    }
    previousIndex = index + token.length;
  }

  if (previousIndex < text.length) nodes.push(text.slice(previousIndex));
  return nodes;
}

/** A small, safe renderer for the authored slide Markdown subset. */
export function SlideMarkdown({ content }: SlideMarkdownProps) {
  const blocks = content
    .trim()
    .split(/\n\s*\n/)
    .filter(Boolean);

  return (
    <div className="space-y-5 text-[1.02rem] leading-8 text-slate-700 selection:bg-amber-200 selection:text-slate-950 sm:text-lg sm:leading-9">
      {blocks.map((block, index) => {
        const lines = block.split("\n");
        return (
          <p key={`${index}-${block.slice(0, 20)}`}>
            {lines.map((line, lineIndex) => (
              <span key={lineIndex}>
                {renderInline(line)}
                {lineIndex < lines.length - 1 && <br />}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}
