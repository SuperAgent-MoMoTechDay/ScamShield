import { Fragment, type ReactNode } from "react";
import { Info, Lightbulb, Warning } from "@phosphor-icons/react";

interface RichMarkdownProps {
  content: string;
  onNavigate?: (path: string) => void;
}

const INLINE_TOKEN_RE =
  /(\[[^\]]+?\]\(\/[a-zA-Z0-9/_-]+\)|\*\*[^*]+?\*\*|<u>[^<]+?<\/u>|==[^=]+?==|`[^`]+?`|\*[^*\n]+?\*)/g;

function renderInline(
  text: string,
  keyPrefix: string,
  onNavigate?: (path: string) => void
): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let tokenIdx = 0;

  INLINE_TOKEN_RE.lastIndex = 0;
  while ((match = INLINE_TOKEN_RE.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    const key = `${keyPrefix}-t-${tokenIdx++}`;

    if (token.startsWith("[") && token.endsWith(")")) {
      const linkMatch = token.match(/^\[([^\]]+)\]\((\/[a-zA-Z0-9/_-]+)\)$/);
      if (linkMatch) {
        const [, label, route] = linkMatch;
        nodes.push(
          <a
            key={key}
            href={route}
            className="cb-md-link"
            onClick={(e) => {
              if (onNavigate) {
                e.preventDefault();
                onNavigate(route);
              }
            }}
          >
            {label}
          </a>
        );
      } else {
        nodes.push(token);
      }
    } else if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("<u>") && token.endsWith("</u>")) {
      nodes.push(
        <span key={key} className="cb-underline">
          {token.slice(3, -4)}
        </span>
      );
    } else if (token.startsWith("==") && token.endsWith("==")) {
      nodes.push(
        <mark key={key} className="cb-highlight">
          {token.slice(2, -2)}
        </mark>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code key={key} className="cb-inline-code">
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(<em key={key}>{token.slice(1, -1)}</em>);
    } else {
      nodes.push(token);
    }

    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

type CalloutKind = "warning" | "tip" | "note";

interface ParsedBlock {
  type: "heading" | "paragraph" | "ul" | "ol" | "callout";
  level?: number;
  kind?: CalloutKind;
  lines: string[];
}

function parseBlocks(markdown: string): ParsedBlock[] {
  const rawLines = markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks: ParsedBlock[] = [];
  let idx = 0;

  while (idx < rawLines.length) {
    const line = rawLines[idx];
    const trimmed = line.trim();

    if (!trimmed) {
      idx += 1;
      continue;
    }

    // Headings (##, ###, ####)
    const headingMatch = trimmed.match(/^(#{2,4})\s+(.+)$/);
    if (headingMatch) {
      blocks.push({
        type: "heading",
        level: headingMatch[1].length,
        lines: [headingMatch[2].trim()],
      });
      idx += 1;
      continue;
    }

    // Blockquote / Callout (> [!WARNING], > [!TIP], > [!NOTE], > ...)
    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      let kind: CalloutKind = "note";
      while (idx < rawLines.length && rawLines[idx].trim().startsWith(">")) {
        const stripped = rawLines[idx].trim().replace(/^>\s?/, "");
        quoteLines.push(stripped);
        idx += 1;
      }

      if (quoteLines.length > 0) {
        const tagMatch = quoteLines[0].match(/^\[!(WARNING|TIP|NOTE)\]\s*(.*)$/i);
        if (tagMatch) {
          const tag = tagMatch[1].toUpperCase();
          kind = tag === "WARNING" ? "warning" : tag === "TIP" ? "tip" : "note";
          quoteLines[0] = tagMatch[2];
        }
      }

      blocks.push({
        type: "callout",
        kind,
        lines: quoteLines.filter((item) => item.trim().length > 0),
      });
      continue;
    }

    // Unordered list (- or *)
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (idx < rawLines.length && /^\s*[-*•]\s+/.test(rawLines[idx])) {
        items.push(rawLines[idx].trim().replace(/^[-*•]\s+/, ""));
        idx += 1;
      }
      blocks.push({ type: "ul", lines: items });
      continue;
    }

    // Ordered list (1. 2. ...)
    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (idx < rawLines.length && /^\s*\d+[.)]\s+/.test(rawLines[idx])) {
        items.push(rawLines[idx].trim().replace(/^\d+[.)]\s+/, ""));
        idx += 1;
      }
      blocks.push({ type: "ol", lines: items });
      continue;
    }

    // Regular paragraph
    const paraLines: string[] = [];
    while (
      idx < rawLines.length &&
      rawLines[idx].trim().length > 0 &&
      !/^#{2,4}\s+/.test(rawLines[idx].trim()) &&
      !rawLines[idx].trim().startsWith(">") &&
      !/^\s*[-*•]\s+/.test(rawLines[idx]) &&
      !/^\s*\d+[.)]\s+/.test(rawLines[idx])
    ) {
      paraLines.push(rawLines[idx].trim());
      idx += 1;
    }
    if (paraLines.length > 0) {
      blocks.push({ type: "paragraph", lines: paraLines });
    }
  }

  return blocks;
}

export function RichMarkdown({ content, onNavigate }: RichMarkdownProps) {
  const blocks = parseBlocks(content);

  return (
    <div className="cb-markdown">
      {blocks.map((block, blockIdx) => {
        const key = `b-${blockIdx}`;

        if (block.type === "heading") {
          return (
            <h4 key={key} className="cb-md-heading">
              {renderInline(block.lines[0], key, onNavigate)}
            </h4>
          );
        }

        if (block.type === "ul") {
          return (
            <ul key={key} className="cb-md-list">
              {block.lines.map((item, itemIdx) => (
                <li key={`${key}-li-${itemIdx}`}>
                  {renderInline(item, `${key}-li-${itemIdx}`, onNavigate)}
                </li>
              ))}
            </ul>
          );
        }

        if (block.type === "ol") {
          return (
            <ol key={key} className="cb-md-list cb-md-list-ordered">
              {block.lines.map((item, itemIdx) => (
                <li key={`${key}-ol-${itemIdx}`}>
                  {renderInline(item, `${key}-ol-${itemIdx}`, onNavigate)}
                </li>
              ))}
            </ol>
          );
        }

        if (block.type === "callout") {
          const kind = block.kind ?? "note";
          const Icon =
            kind === "warning" ? Warning : kind === "tip" ? Lightbulb : Info;
          return (
            <div key={key} className={`cb-callout is-${kind}`}>
              <span className="cb-callout-icon" aria-hidden="true">
                <Icon size={16} weight="fill" />
              </span>
              <div className="cb-callout-content">
                {block.lines.map((line, lineIdx) => (
                  <p key={`${key}-c-${lineIdx}`}>
                    {renderInline(line, `${key}-c-${lineIdx}`, onNavigate)}
                  </p>
                ))}
              </div>
            </div>
          );
        }

        return (
          <p key={key} className="cb-md-paragraph">
            {block.lines.map((line, lineIdx) => (
              <Fragment key={`${key}-p-${lineIdx}`}>
                {lineIdx > 0 && <br />}
                {renderInline(line, `${key}-p-${lineIdx}`, onNavigate)}
              </Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}
