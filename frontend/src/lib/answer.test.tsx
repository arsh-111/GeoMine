import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import askTargets from "../test/fixtures/ask_targets.json";
import { AnswerText, parseBlocks } from "./answer";

const html = (text: string) => render(<AnswerText text={text} />).container.querySelector(".answer")!;

describe("AnswerText (light markdown -> React nodes)", () => {
  it("splits paragraphs, bullet and numbered lists", () => {
    const blocks = parseBlocks("Intro line\nsecond line\n\n- a\n* b\n1. one\n2) two\n\nOutro");
    expect(blocks).toEqual([
      { kind: "p", lines: ["Intro line", "second line"] },
      { kind: "ul", items: [{ n: undefined, text: "a", sub: [] }, { n: undefined, text: "b", sub: [] }] },
      { kind: "ol", items: [{ n: 1, text: "one", sub: [] }, { n: 2, text: "two", sub: [] }] },
      { kind: "p", lines: ["Outro"] },
    ]);
  });

  it("keeps the numbers written in the answer, also across blank lines", () => {
    const el = html("3. third\n7. seventh\n\n8. eighth");
    expect(el.querySelectorAll("ol")).toHaveLength(1);
    expect([...el.querySelectorAll("ol > li")].map((li) => (li as HTMLLIElement).value)).toEqual([3, 7, 8]);
  });

  it("nests indented sub-items instead of breaking the numbered list", () => {
    const el = html("1. Target A\n   - driver x\n   - driver y\n2. Target B");
    expect(el.querySelectorAll("ol")).toHaveLength(1);
    expect([...el.querySelectorAll("ol > li")].map((li) => (li as HTMLLIElement).value)).toEqual([1, 2]);
    expect(el.querySelectorAll("ol > li:first-child > ul > li")).toHaveLength(2);
  });

  it("renders bold and inline code, and leaves no literal ** for well-formed markup", () => {
    const el = html("Score **44.4** in `c_374_399`\n- **source**: 1.00");
    expect(el.querySelectorAll("strong")).toHaveLength(2);
    expect(el.querySelector("code")?.textContent).toBe("c_374_399");
    expect(el.querySelector("li")?.textContent).toBe("source: 1.00");
    expect(el.textContent).not.toContain("**");
  });

  it("keeps an unmatched ** as literal text instead of producing broken markup", () => {
    const el = html("growth of **10 % here");
    expect(el.querySelector("strong")).toBeNull();
    expect(el.textContent).toBe("growth of **10 % here");
  });

  it("never interprets HTML in the answer", () => {
    const el = html('<img src=x onerror="alert(1)"> **<b>x</b>**');
    expect(el.querySelector("img")).toBeNull();
    expect(el.querySelector("b")).toBeNull();
    expect(el.textContent).toContain("<img src=x");
  });

  it("renders a real numbered answer from the API as an ordered list with every number kept", () => {
    const answer = (askTargets as { answer: string }).answer;
    const el = html(answer);
    const items = el.querySelectorAll("ol > li");
    expect(items.length).toBe(5);
    for (const n of answer.match(/\d+(\.\d+)?/g)!.filter((n) => n.includes("."))) {
      expect(el.textContent).toContain(n); // rendering must not drop grounded numbers
    }
  });
});
