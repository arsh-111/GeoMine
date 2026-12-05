import { Fragment, type ReactNode } from "react";

/**
 * Render an analyst answer (plain text with light markdown) as React nodes - never as HTML.
 * Supported: paragraphs (blank-line separated), "- " / "* " bullet lists, "1. " numbered lists (the numbers
 * written in the answer are kept, because they are part of what the grounding check approved), one level of
 * indented sub-items, **bold** and `code`. Anything else (including an unmatched "**") stays literal text,
 * so a malformed LLM answer can never inject markup.
 */
export interface ListItem {
  n?: number; // number as written in the answer (numbered lists)
  text: string;
  sub: string[]; // indented sub-items
}
export type Block = { kind: "p"; lines: string[] } | { kind: "ul" | "ol"; items: ListItem[] };

const ITEM = /^(\s*)(?:([-*])|(\d+)[.)])\s+(.*)$/;

export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let blank = false; // a blank line was seen since the last block content
  for (const raw of text.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trimEnd();
    if (!line.trim()) {
      blank = true;
      continue;
    }
    const last = blocks[blocks.length - 1];
    const m = ITEM.exec(line);
    const indented = /^\s{2,}\S/.test(raw);
    if (m) {
      const kind = m[2] ? "ul" : "ol";
      const item = m[4]!;
      if (indented && last && last.kind !== "p") {
        last.items[last.items.length - 1]!.sub.push(item); // nested under the previous item
      } else if (last && last.kind === kind) {
        last.items.push({ n: m[3] ? Number(m[3]) : undefined, text: item, sub: [] }); // also across blank lines
      } else {
        blocks.push({ kind, items: [{ n: m[3] ? Number(m[3]) : undefined, text: item, sub: [] }] });
      }
    } else if (last && last.kind !== "p" && indented && !blank) {
      const it = last.items[last.items.length - 1]!; // wrapped continuation of a list item
      if (it.sub.length) it.sub[it.sub.length - 1] += ` ${line.trim()}`;
      else it.text += ` ${line.trim()}`;
    } else if (last && last.kind === "p" && !blank) {
      last.lines.push(line.trim());
    } else {
      blocks.push({ kind: "p", lines: [line.trim()] });
    }
    blank = false;
  }
  return blocks;
}

const INLINE = /\*\*([^*\n]+?)\*\*|`([^`\n]+)`/g;

export function renderInline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let at = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > at) out.push(text.slice(at, m.index));
    out.push(m[1] !== undefined ? <strong key={m.index}>{m[1]}</strong> : <code key={m.index}>{m[2]}</code>);
    at = m.index + m[0].length;
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}

function Item({ it }: { it: ListItem }) {
  return (
    <li value={it.n}>
      {renderInline(it.text)}
      {it.sub.length > 0 && <ul>{it.sub.map((s, k) => <li key={k}>{renderInline(s)}</li>)}</ul>}
    </li>
  );
}

export function AnswerText({ text }: { text: string }) {
  return (
    <div className="answer">
      {parseBlocks(text).map((b, i) => {
        if (b.kind === "p") {
          return (
            <p key={i}>
              {b.lines.map((l, j) => (
                <Fragment key={j}>
                  {j > 0 && <br />}
                  {renderInline(l)}
                </Fragment>
              ))}
            </p>
          );
        }
        const items = b.items.map((it, j) => <Item key={j} it={it} />);
        return b.kind === "ul" ? <ul key={i}>{items}</ul> : <ol key={i}>{items}</ol>;
      })}
    </div>
  );
}
