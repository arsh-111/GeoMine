/// <reference types="node" />
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import type { Target } from "../api/client";
import { TargetList, targetReason } from "../components/TargetList";
import explain from "../test/fixtures/explain_cloncurry.json";
import targetsJson from "../test/fixtures/targets.json";
import { fmtPointsLost, splitDriver } from "./format";
import { tieGroups, tieNote } from "./targets";

const targets = targetsJson.targets as unknown as Target[];
const t = (rank: number, score: number): Target => ({ ...targets[0]!, rank, score, cell_id: `c_${rank}` });

describe("splitDriver (API driver string -> display parts)", () => {
  it("splits points, component, criterion code, description and source layer", () => {
    expect(splitDriver(targets[0]!.top_drivers[0]!)).toEqual({
      points: 24.8,
      component: "pathway",
      code: "P2a",
      text: "within 75 km of a crustal domain boundary, hanging-wall side (crustal-scale fluid pathway)",
      source: "Major Crustal Boundaries",
    });
  });

  it("handles component-level drivers (no code, no source) and negative points", () => {
    expect(splitDriver(explain.drivers[0]!.text)).toEqual({
      points: -37.0,
      component: "deposition",
      code: undefined,
      text: "limited deposition evidence (component 0.12 of 1)",
      source: undefined,
    });
  });

  it("returns null for text in an unknown format, so callers show it unchanged", () => {
    expect(splitDriver("supported by P2a (pathway), T1a (deposition)")).toBeNull();
    expect(splitDriver("")).toBeNull();
  });

  it("prints a zero loss as 0, never +0.0", () => {
    expect(fmtPointsLost(0)).toBe("0");
    expect(fmtPointsLost(17.08)).toBe("17.1");
  });
});

describe("tie detection keeps the API order and adds no precision", () => {
  it("reports exact ties with the API's count and score", () => {
    expect(tieGroups(targets)).toEqual([{ first: 1, last: 5, label: "100.0", exact: true }]);
    expect(tieNote(targets)).toBe("All 5 targets share a score of 100.0.");
    const twenty = Array.from({ length: 20 }, (_, i) => t(i + 1, 87.25));
    expect(tieNote(twenty)).toBe("All 20 targets share a score of 87.3."); // count and score are not hardcoded
  });

  it("separates exact ties from values that only look equal after rounding", () => {
    const ts = [t(1, 100), t(2, 100), t(3, 98.44), t(4, 98.36), t(5, 90)];
    expect(tieGroups(ts)).toEqual([
      { first: 1, last: 2, label: "100.0", exact: true },
      { first: 3, last: 4, label: "98.4", exact: false },
    ]);
    expect(tieNote(ts)).toBe(
      "Targets 1–2 share a score of 100.0. Targets 3–4 show 98.4 after rounding; their scores differ slightly.",
    );
  });

  it("is silent when no two targets display the same score", () => {
    expect(tieNote([t(1, 99), t(2, 98)])).toBeNull();
  });
});

describe("Exploration target sidebar", () => {
  const ranking = "baseline score desc; ties: Model A percentile desc, refit spread asc, cell id";
  const many = (n: number) => Array.from({ length: n }, (_, i) =>
    ({ ...targets[i % targets.length]!, rank: i + 1, cell_id: `c_${i}` }));
  const ready = (ts: Target[], extra: object = {}) =>
    render(<TargetList state={{ status: "ready", targets: ts, ranking, ...extra }} onSearch={vi.fn()} onSelect={vi.fn()} />);

  it("rows show only target, score, reliability (dot + text) and distance; the reason is the row's description", () => {
    ready(targets);
    expect(screen.getByRole("heading", { name: "Exploration targets" })).toBeVisible();
    const first = screen.getByRole("button", { name: /^Target 1,/ });
    expect(first.querySelector(".rank")).toHaveTextContent(/^1$/); // same text as the map marker
    expect(first).toHaveTextContent("100.0");
    expect(first).toHaveTextContent("High"); // readable text, not colour alone
    expect(first.querySelector(".dot.high")).not.toBeNull();
    expect(first).toHaveTextContent("11 km");
    expect(first).not.toHaveTextContent(/P2a|Model A|refit|p99/);
    expect(first).toHaveAccessibleDescription(
      "Within 75 km of a crustal domain boundary, hanging-wall side (crustal-scale fluid pathway) (pathway)");
    expect(first).toHaveAttribute("title", targetReason(targets[0]!));
  });

  it.each([5, 10, 20, 50])("renders all %i targets in API order with the count from the response", (n) => {
    const ts = many(n);
    ready(ts);
    const rows = within(screen.getByRole("list")).getAllByRole("button");
    expect(rows).toHaveLength(n);
    expect(rows.map((r) => r.querySelector(".rank")!.textContent)).toEqual(ts.map((x) => String(x.rank)));
    expect(screen.getByRole("status")).toHaveTextContent(`${n} targets`);
    expect(screen.getByRole("note")).toHaveTextContent(`All ${n} targets share a score of 100.0.`);
  });

  it("marks only the selected row", () => {
    render(<TargetList state={{ status: "ready", targets }} onSearch={vi.fn()} onSelect={vi.fn()}
      selectedCellId={targets[2]!.cell_id} />);
    const rows = within(screen.getByRole("list")).getAllByRole("button");
    expect(rows.filter((r) => r.classList.contains("selected"))).toEqual([rows[2]]);
    expect(rows[2]).toHaveAttribute("aria-current", "true");
    expect(rows[0]).not.toHaveAttribute("aria-current");
  });

  it("the ranking dialog opens from the notice, shows the API rule and tie-break values, closes on Escape and restores focus", async () => {
    ready(targets);
    const dialog = screen.getByRole("dialog", { hidden: true });
    expect(dialog).not.toBeVisible();
    expect(screen.queryByRole("table")).toBeNull(); // no inline tie-break table in the sidebar
    const link = within(screen.getByRole("note")).getByRole("button", { name: "View ranking method" });
    await userEvent.click(link);
    expect(dialog).toBeVisible();
    expect(dialog).toHaveAccessibleName("Ranking method");
    expect(within(dialog).getByText(ranking)).toBeVisible(); // verbatim
    expect(within(dialog).getByText(/order among them is not a difference in prospectivity/)).toBeVisible();
    const table = within(dialog).getByRole("table", { name: /Tie-break values/ });
    const row1 = within(table).getByRole("row", { name: /^1 / });
    expect(row1).toHaveTextContent(targets[0]!.cell_id);
    expect(row1).toHaveTextContent(`p${targets[0]!.tiebreak_model_A_percentile!.toFixed(2)}`);
    expect(row1).toHaveTextContent(`±${targets[0]!.tiebreak_refit_pct_std!.toFixed(2)}`);
    expect(within(table).getAllByRole("row")).toHaveLength(targets.length + 1);
    await userEvent.keyboard("{Escape}");
    expect(dialog).not.toBeVisible();
    expect(link).toHaveFocus();
    await userEvent.click(link);
    await userEvent.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(dialog).not.toBeVisible();
    expect(link).toHaveFocus();
  });

  it("rounded-only ties: says the scores differ and lists no tie-break values", async () => {
    const rounded = [{ ...targets[0]!, score: 98.44 }, { ...targets[1]!, rank: 2, score: 98.36 }];
    ready(rounded);
    expect(screen.getByRole("note")).toHaveTextContent("All 2 targets show 98.4 after rounding; their scores differ slightly.");
    await userEvent.click(screen.getByRole("button", { name: "View ranking method" }));
    expect(within(screen.getByRole("dialog")).queryByRole("table")).toBeNull();
  });

  it("no notice without a tie; the method link stays next to the count; no values when the API gives none", async () => {
    ready([{ ...targets[0]!, score: 99 }, { ...targets[1]!, rank: 2, score: 98 }]);
    expect(screen.queryByRole("note")).toBeNull();
    expect(within(screen.getByRole("status")).getByRole("button", { name: "View ranking method" })).toBeVisible();
    cleanup();
    ready(targets.map((x) => ({ ...x, tiebreak_model_A_percentile: null, tiebreak_refit_pct_std: null })));
    await userEvent.click(screen.getByRole("button", { name: "View ranking method" }));
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("loading, empty and error states are distinct", () => {
    const { rerender } = render(<TargetList state={{ status: "loading" }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading targets…");
    expect(screen.getByLabelText("Loading targets")).toHaveAttribute("aria-busy", "true");
    rerender(<TargetList state={{ status: "ready", targets: [] }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.getByText(/No target matches these filters/)).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent("0 targets");
    rerender(<TargetList state={{ status: "error", error: new Error("boom") }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.getByRole("alert")).toBeVisible();
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("fall back to the raw driver text, then to the API reason, without inventing one", () => {
    const odd = { ...targets[0]!, top_drivers: ["unrecognised driver format"] };
    const none = { ...targets[1]!, rank: 2, top_drivers: [] };
    render(<TargetList state={{ status: "ready", targets: [odd, none] }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.getByRole("button", { name: /^Target 1,/ })).toHaveAccessibleDescription("unrecognised driver format");
    expect(screen.getByRole("button", { name: /^Target 2,/ })).toHaveAccessibleDescription(targets[1]!.reason);
  });
});

/** WCAG 2.x relative-luminance contrast ratio of two #rrggbb colours. */
function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((i) => {
      const c = parseInt(hex.slice(i, i + 2), 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * bl!;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

describe("colour tokens (computed from styles.css; not a substitute for an in-browser audit)", () => {
  const css = readFileSync("src/styles.css", "utf8"); // vitest runs from frontend/
  const token = (name: string) => new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`).exec(css)![1]!;

  it("text and badge pairs meet 4.5:1", () => {
    expect(contrast("#ffffff", token("c-low"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast("#ffffff", token("c-high"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token("ink"), token("c-medium"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token("ink-2"), token("sheet"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token("ink-2"), token("paper"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token("accent"), token("sheet"))).toBeGreaterThanOrEqual(4.5);
  });
});
