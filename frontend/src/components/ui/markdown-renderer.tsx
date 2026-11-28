import React from "react";
import { Link } from "react-router-dom";

import type { CitationItem } from "@/types/api";

interface MarkdownRendererProps {
  content: string;
  citations?: CitationItem[];
}

function renderInline(text: string, citationMap: Map<string, CitationItem>): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`|\[S\d+(?:,\s*S\d+)*\])/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(
        <strong key={`${match.index}-b`} className="font-semibold text-foreground">
          {token.slice(2, -2)}
        </strong>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(
        <code
          key={`${match.index}-c`}
          className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-foreground"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("[S")) {
      const labels = token
        .slice(1, -1)
        .split(",")
        .map((s) => s.trim());
      parts.push(
        <span key={`${match.index}-cit`} className="inline-flex flex-wrap gap-1 align-baseline">
          {labels.map((lbl) => {
            const cit = citationMap.get(lbl);
            if (!cit) {
              return (
                <span
                  key={lbl}
                  className="rounded bg-secondary px-1.5 py-0.5 font-mono text-[11px]"
                >
                  [{lbl}]
                </span>
              );
            }
            return (
              <Link
                key={`${lbl}-${cit.chunk_id}`}
                to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                title={`${cit.paper_title} (p. ${cit.page_number}) — ${cit.snippet}`}
                className="rounded border border-primary/30 bg-primary/10 px-1.5 py-0.5 font-mono text-[11px] font-medium text-primary hover:bg-primary/20"
              >
                [{lbl}, p.{cit.page_number}]
              </Link>
            );
          })}
        </span>
      );
    }
    lastIndex = tokenRegex.lastIndex;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

export function MarkdownRenderer({ content, citations = [] }: MarkdownRendererProps) {
  const citationMap = new Map<string, CitationItem>();
  citations.forEach((cit) => citationMap.set(cit.source_label, cit));

  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];
  let orderedList = false;
  let codeLines: string[] = [];
  let inCodeBlock = false;

  const flushList = (keyPrefix: number) => {
    if (listItems.length === 0) return;
    const Tag = orderedList ? "ol" : "ul";
    blocks.push(
      <Tag
        key={`list-${keyPrefix}`}
        className={
          orderedList
            ? "my-2 list-decimal space-y-1 pl-5 text-sm"
            : "my-2 list-disc space-y-1 pl-5 text-sm"
        }
      >
        {listItems.map((item, idx) => (
          <li key={idx} className="leading-relaxed">
            {renderInline(item, citationMap)}
          </li>
        ))}
      </Tag>
    );
    listItems = [];
  };

  lines.forEach((rawLine, idx) => {
    const trimmed = rawLine.trim();

    if (trimmed.startsWith("```")) {
      flushList(idx);
      if (inCodeBlock) {
        blocks.push(
          <pre
            key={`code-${idx}`}
            className="my-2 overflow-x-auto rounded-lg border bg-muted/60 p-3 font-mono text-xs"
          >
            {codeLines.join("\n")}
          </pre>
        );
        codeLines = [];
        inCodeBlock = false;
      } else {
        inCodeBlock = true;
      }
      return;
    }

    if (inCodeBlock) {
      codeLines.push(rawLine);
      return;
    }

    if (!trimmed) {
      flushList(idx);
      return;
    }

    if (trimmed.startsWith("### ")) {
      flushList(idx);
      blocks.push(
        <h3 key={`h3-${idx}`} className="mt-3 text-sm font-semibold text-foreground first:mt-0">
          {renderInline(trimmed.slice(4), citationMap)}
        </h3>
      );
      return;
    }
    if (trimmed.startsWith("## ")) {
      flushList(idx);
      blocks.push(
        <h2 key={`h2-${idx}`} className="mt-4 text-base font-bold text-foreground first:mt-0">
          {renderInline(trimmed.slice(3), citationMap)}
        </h2>
      );
      return;
    }
    if (trimmed.startsWith("# ")) {
      flushList(idx);
      blocks.push(
        <h1 key={`h1-${idx}`} className="mt-4 text-lg font-bold text-foreground first:mt-0">
          {renderInline(trimmed.slice(2), citationMap)}
        </h1>
      );
      return;
    }

    const bulletMatch = trimmed.match(/^[-*]\s+(.+)$/);
    if (bulletMatch) {
      if (orderedList && listItems.length > 0) flushList(idx);
      orderedList = false;
      listItems.push(bulletMatch[1]);
      return;
    }

    const orderedMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (orderedMatch) {
      if (!orderedList && listItems.length > 0) flushList(idx);
      orderedList = true;
      listItems.push(orderedMatch[1]);
      return;
    }

    flushList(idx);
    blocks.push(
      <p key={`p-${idx}`} className="my-1.5 text-sm leading-relaxed">
        {renderInline(trimmed, citationMap)}
      </p>
    );
  });

  flushList(lines.length);

  return <div className="space-y-1">{blocks}</div>;
}
