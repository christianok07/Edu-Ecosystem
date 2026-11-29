import type { ReactNode } from "react";

interface SlideMarkdownProps {
  content: string;
}

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  // Render text as React nodes only; HTML and links from PDFs/model output are
  // deliberately not interpreted. Math delimiters are shown as readable math.
  const tokenPattern = /(\$\$[^$]+\$\$|\$[^$\n]+\$|\\\([^)\n]+\\\)|\`[^\`\n]+\`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;
  const nodes: ReactNode[] = [];
  let previousIndex = 0;

  for (const match of text.matchAll(tokenPattern)) {
    const token = match[0];
    const index = match.index ?? 0;
    if (index > previousIndex) nodes.push(text.slice(previousIndex, index));

    if (token.startsWith("$")) {
      const delimiters = token.startsWith("$$") ? 2 : 1;
      nodes.push(
        <span
          aria-label={"Mathematical expression " + token.slice(delimiters, -delimiters)}
          className="rounded bg-indigo-50 px-1 font-mono text-[0.95em] text-indigo-950"
          key={keyPrefix + "-" + index + "-math"}
          role="math"
        >
          {token.slice(delimiters, -delimiters)}
        </span>
      );
    } else if (token.startsWith("\\(")) {
      nodes.push(
        <span
          aria-label={"Mathematical expression " + token.slice(2, -2)}
          className="rounded bg-indigo-50 px-1 font-mono text-[0.95em] text-indigo-950"
          key={keyPrefix + "-" + index + "-latex"}
          role="math"
        >
          {token.slice(2, -2)}
        </span>
      );
    } else if (token.startsWith("\`")) {
      nodes.push(
        <code
          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[0.9em] text-slate-800"
          key={keyPrefix + "-" + index + "-code"}
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("**")) {
      nodes.push(
        <strong className="font-semibold text-slate-900" key={keyPrefix + "-" + index + "-strong"}>
          {token.slice(2, -2)}
        </strong>
      );
    } else {
      nodes.push(
        <em className="italic" key={keyPrefix + "-" + index + "-em"}>
          {token.slice(1, -1)}
        </em>
      );
    }
    previousIndex = index + token.length;
  }

  if (previousIndex < text.length) nodes.push(text.slice(previousIndex));
  return nodes;
}

/** Safe lightweight Markdown renderer shared by slides and AI Tutor responses. */
export function SlideMarkdown({ content }: SlideMarkdownProps) {
  const blocks = content.trim().split(/\n\s*\n/).filter(Boolean);

  return (
    <div className="space-y-4 text-[1.02rem] leading-8 text-slate-700 selection:bg-amber-200 selection:text-slate-950 sm:text-lg sm:leading-9">
      {blocks.map((block, index) => {
        const lines = block.split("\n");
        const heading = lines.length === 1 ? /^(#{1,3})\s+(.+)$/.exec(lines[0]) : null;
        const isUnorderedList = lines.every((line) => /^\s*[-*]\s+/.test(line));
        const isOrderedList = lines.every((line) => /^\s*\d+[.)]\s+/.test(line));

        if (heading) {
          const Heading = heading[1].length === 1 ? "h2" : "h3";
          return (
            <Heading className="text-base font-semibold leading-6 text-slate-950" key={"heading-" + index}>
              {renderInline(heading[2], "heading-" + index)}
            </Heading>
          );
        }

        if (isUnorderedList || isOrderedList) {
          const List = isOrderedList ? "ol" : "ul";
          const listStyle = isOrderedList ? "list-decimal" : "list-disc";
          return (
            <List className={"space-y-1 pl-6 text-sm leading-6 " + listStyle} key={"list-" + index}>
              {lines.map((line, lineIndex) => {
                const item = line.replace(/^\s*(?:[-*]|\d+[.)])\s+/, "");
                return <li key={"item-" + index + "-" + lineIndex}>{renderInline(item, "item-" + index + "-" + lineIndex)}</li>;
              })}
            </List>
          );
        }

        if ((block.startsWith("$$") && block.endsWith("$$")) || (block.startsWith("\\[") && block.endsWith("\\]"))) {
          const expression = block.slice(2, -2);
          return (
            <div className="overflow-x-auto rounded-xl bg-indigo-50 px-4 py-3 text-center font-mono text-sm text-indigo-950" key={"display-math-" + index} role="math">
              {expression.trim()}
            </div>
          );
        }

        return (
          <p className="whitespace-pre-line" key={"paragraph-" + index}>
            {lines.map((line, lineIndex) => (
              <span key={"line-" + index + "-" + lineIndex}>
                {renderInline(line, "line-" + index + "-" + lineIndex)}
                {lineIndex < lines.length - 1 && <br />}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}
