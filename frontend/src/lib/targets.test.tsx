/// <reference types="node" />
import { render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import type { Target } from "../api/client";
import { TargetList } from "../components/TargetList";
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
  it("reports exact ties", () => {
    expect(tieGroups(targets)).toEqual([{ first: 1, last: 5, label: "100.0", exact: true }]);
    expect(tieNote(targets)).toBe("All 5 targets have the same score (100.0).");
  });

  it("separates exact ties from values that only look equal after rounding", () => {
    const ts = [t(1, 100), t(2, 100), t(3, 98.44), t(4, 98.36), t(5, 90)];
    expect(tieGroups(ts)).toEqual([
      { first: 1, last: 2, label: "100.0", exact: true },
      { first: 3, last: 4, label: "98.4", exact: false },
    ]);
    expect(tieNote(ts)).toBe(
      "Targets 1–2 have the same score (100.0). Targets 3–4 show 98.4 after rounding; their scores differ slightly.",
    );
  });

  it("is silent when no two targets display the same score", () => {
    expect(tieNote([t(1, 99), t(2, 98)])).toBeNull();
  });
});

describe("TargetList cards", () => {
  it("show score, reliability, distance and one plain reason; codes stay off the card", () => {
    render(<TargetList state={{ status: "ready", targets, ranking: "baseline score desc; ties: Model A percentile desc" }}
      onSearch={vi.fn()} onSelect={vi.fn()} />);
    const first = screen.getByRole("button", { name: /^Target 1,/ });
    expect(first).toHaveTextContent("100.0");
    expect(first).toHaveTextContent("high");
    expect(first).toHaveTextContent("11 km from known deposits");
    expect(first).toHaveTextContent("Within 75 km of a crustal domain boundary");
    expect(first).not.toHaveTextContent("P2a");
    expect(first.querySelector(".target-reason")).toHaveAttribute("title", targets[0]!.top_drivers[0]);
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("All 5 targets have the same score (100.0).");
    expect(note).toHaveTextContent("baseline score desc; ties: Model A percentile desc"); // the API's rule, verbatim
  });

  it("show the API's tie-break values on tied cards only, so equal scores are explained", () => {
    const untied = [{ ...targets[0]!, score: 99 }, { ...targets[1]!, rank: 2, score: 98 }];
    const { rerender } = render(<TargetList state={{ status: "ready", targets, ranking: "baseline score desc" }}
      onSearch={vi.fn()} onSelect={vi.fn()} />);
    const first = screen.getByRole("button", { name: /^Target 1,/ });
    expect(first).toHaveTextContent(
      `Tie broken by Model A p${targets[0]!.tiebreak_model_A_percentile!.toFixed(2)} · refit spread ±` +
      targets[0]!.tiebreak_refit_pct_std!.toFixed(2));
    expect(screen.getByRole("note")).toHaveTextContent(/Each tied card shows its tie-break values/);
    rerender(<TargetList state={{ status: "ready", targets: untied }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.queryByText(/Tie broken by/)).toBeNull();
    // PU-bagging targets carry no baseline tie-break keys: nothing is shown
    const pu = targets.map((x) => ({ ...x, tiebreak_model_A_percentile: null, tiebreak_refit_pct_std: null }));
    rerender(<TargetList state={{ status: "ready", targets: pu }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.queryByText(/Tie broken by/)).toBeNull();
  });

  it("fall back to the raw driver text, then to the API reason, without inventing one", () => {
    const odd = { ...targets[0]!, top_drivers: ["unrecognised driver format"] };
    const none = { ...targets[1]!, top_drivers: [] };
    render(<TargetList state={{ status: "ready", targets: [odd, none] }} onSearch={vi.fn()} onSelect={vi.fn()} />);
    expect(screen.getByText("unrecognised driver format")).toBeVisible();
    expect(screen.getByText(targets[1]!.reason)).toBeVisible();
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
