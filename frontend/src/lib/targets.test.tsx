/// <reference types="node" />
import { render, screen, within } from "@testing-library/react";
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
  it("reports exact ties at the maximum without inventing differences", () => {
    expect(tieGroups(targets)).toEqual([{ first: 1, last: 5, label: "100.0", exact: true }]);
    expect(tieNote(targets)).toBe(
      "All 5 targets share the maximum prospectivity score (100.0). Their order uses secondary ranking criteria.");
  });

  it("separates exact ties from values that only look equal after rounding", () => {
    const ts = [t(1, 100), t(2, 100), t(3, 98.44), t(4, 98.36), t(5, 90)];
    expect(tieGroups(ts)).toEqual([
      { first: 1, last: 2, label: "100.0", exact: true },
      { first: 3, last: 4, label: "98.4", exact: false },
    ]);
    expect(tieNote(ts)).toBe(
      "Targets 1–2 share the maximum prospectivity score (100.0). Their order uses secondary ranking criteria. " +
      "Targets 3–4 show 98.4 after rounding; their scores differ slightly.",
    );
    // an exact tie below 100 is "the same score", never "the maximum"
    expect(tieNote([t(1, 80), t(2, 80)])).toBe(
      "All 2 targets share the same score (80.0). Their order uses secondary ranking criteria.");
  });

  it("is silent when no two targets display the same score", () => {
    expect(tieNote([t(1, 99), t(2, 98)])).toBeNull();
  });
});

describe("TargetList rows", () => {
  const ranking = "baseline score desc; ties: Model A percentile desc, refit spread asc, cell id";

  it("show only rank, score, reliability and distance by default; the reason is the row's description", () => {
    render(<TargetList state={{ status: "ready", targets, ranking }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    const first = screen.getByRole("button", { name: /^Target 1,/ });
    expect(first).toHaveTextContent("1");
    expect(first).toHaveTextContent("100.0");
    expect(first).toHaveTextContent("high");
    expect(first).toHaveTextContent("11 km");
    expect(first).not.toHaveTextContent(/P2a|Model A|refit/);
    // one-line reason: accessible description + tooltip (full text is in the Location inspector)
    expect(first).toHaveAccessibleDescription(
      "Within 75 km of a crustal domain boundary, hanging-wall side (crustal-scale fluid pathway) (pathway)");
    expect(first).toHaveAttribute("title", targetReason(targets[0]!));
  });

  it("explain a tie once above the list; values and the rule sit behind 'How are they ordered?'", async () => {
    render(<TargetList state={{ status: "ready", targets, ranking }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("All 5 targets share the maximum prospectivity score (100.0).");
    const summary = screen.getByText("How are they ordered?");
    expect(summary.tagName).toBe("SUMMARY"); // native disclosure: keyboard and screen-reader operable
    const table = screen.getByRole("table", { name: /Tie-break values/ });
    expect(table).not.toBeVisible();
    expect(screen.getByText(ranking)).not.toBeVisible();
    await userEvent.click(summary);
    expect(table).toBeVisible();
    expect(screen.getByText(ranking)).toBeVisible(); // the API's rule, verbatim
    const row1 = within(table).getByRole("row", { name: /^1 / });
    expect(row1).toHaveTextContent(`p${targets[0]!.tiebreak_model_A_percentile!.toFixed(2)}`);
    expect(row1).toHaveTextContent(`±${targets[0]!.tiebreak_refit_pct_std!.toFixed(2)}`);
    expect(within(table).getAllByRole("row")).toHaveLength(targets.length + 1);
  });

  it("show no tie disclosure without an exact tie, and no values when the API gives none", () => {
    const rounded = [{ ...targets[0]!, score: 98.44 }, { ...targets[1]!, rank: 2, score: 98.36 }];
    const { rerender } = render(<TargetList state={{ status: "ready", targets: rounded, ranking }}
      onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.getByRole("note")).toHaveTextContent("show 98.4 after rounding");
    expect(screen.queryByText("How are they ordered?")).toBeNull();
    const pu = targets.map((x) => ({ ...x, tiebreak_model_A_percentile: null, tiebreak_refit_pct_std: null }));
    rerender(<TargetList state={{ status: "ready", targets: pu, ranking }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.queryByRole("table")).toBeNull();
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
