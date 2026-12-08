import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Health, Meta } from "../api/client";
import healthJson from "../test/fixtures/health.json";
import metaJson from "../test/fixtures/meta.json";
import { parseValidation } from "../lib/meta";
import { ModelPanel } from "./ModelPanel";

const meta = metaJson as unknown as Meta;
const health = healthJson as unknown as Health;

describe("parseValidation", () => {
  it("reads metrics, candidates and counts from /meta without hard-coding values", () => {
    const v = parseValidation(meta)!;
    expect(v.servedModel).toBe("baseline");
    expect(v.nDeposits).toBe(meta.validation.n_deposits_tested);
    expect(v.metrics.map((m) => m.method)).toEqual(
      (meta.validation.metrics as { method: string }[]).map((m) => m.method));
    const base = v.metrics.find((m) => m.method === "baseline")!;
    expect(base.cap10).toBe(0.72);
    expect(base.meanFoldAuc).toBe(0.9033);
    expect(v.candidates.find((c) => c.name === "model_B")).toEqual({
      name: "model_B", delta: 0.029, ci: [0.0152, 0.0707], qualifies: false, failedChecks: ["layer_level_attribution"] });
  });

  it("tolerates missing or malformed fields", () => {
    expect(parseValidation(null)).toBeNull();
    expect(parseValidation({ validation: {} } as unknown as Meta)).toEqual(expect.objectContaining({ metrics: [], candidates: [] }));
    const odd = parseValidation({ validation: { metrics: [{ method: "x", auc: "high" }, 3], selection: { candidates: { m: 1 } } } } as unknown as Meta)!;
    expect(odd.metrics).toEqual([expect.objectContaining({ method: "x", auc: undefined })]);
    expect(odd.candidates).toEqual([{ name: "m", delta: undefined, ci: undefined, qualifies: false, failedChecks: [] }]);
  });
});

describe("ModelPanel", () => {
  it("shows the served model, capture@10 and pooled AUC first, with n deposits and the GA caveat", () => {
    render(<ModelPanel meta={meta} health={health} />);
    expect(screen.getByText("Baseline (label-free)", { selector: "strong" })).toBeVisible();
    expect(screen.getByText(health.model_versions.baseline!)).toBeVisible();
    const main = screen.getByRole("table", { name: /Capture@10: share of known deposits/ });
    const row = within(main).getByRole("row", { name: /^Baseline/ });
    expect(row).toHaveTextContent("72% [0.41, 0.91]");
    expect(row).toHaveTextContent("0.90 [0.80, 0.96]");
    expect(within(main).getByRole("columnheader", { name: "AUC (pooled)" })).toBeVisible();
    expect(within(main).getByRole("row", { name: /GA consistently-mapped assessment \*/ })).toBeVisible();
    expect(screen.getByText(/\* GA maps were built knowing deposit locations/)).toBeVisible();
    expect(screen.getByText("28", { selector: "dd" })).toBeVisible();
    expect(screen.getByText(/Results rest on 28 known deposits/)).toBeVisible();
    expect(screen.getByText(/REPORT\.md/)).toBeVisible();
  });

  it("keeps mean-fold and worst-fold AUC apart from the pooled AUC, behind 'More metrics'", async () => {
    render(<ModelPanel meta={meta} health={health} />);
    const more = screen.getByRole("table", { name: /Mean-fold AUC averages/ });
    expect(more).not.toBeVisible();
    await userEvent.click(screen.getByText("More metrics"));
    expect(more).toBeVisible();
    expect(within(more).getByRole("columnheader", { name: "Mean-fold AUC" })).toBeVisible();
    expect(within(more).getByRole("columnheader", { name: "Worst-fold AUC" })).toBeVisible();
    expect(within(more).getByRole("row", { name: /^Baseline/ })).toHaveTextContent(/60%.*76%.*0\.90.*0\.80/);
  });

  it("explains why each candidate was not selected, from the metadata", () => {
    render(<ModelPanel meta={meta} health={health} />);
    const sel = screen.getByRole("table", { name: /Gain in mean-fold AUC/ });
    expect(within(sel).getByRole("row", { name: /^Model B/ })).toHaveTextContent(
      "+0.029 [0.015, 0.071]not selected: no exact layer-level attribution");
    expect(within(sel).getByRole("row", { name: /^PU bagging/ })).toHaveTextContent(/-0\.034.*worst fold falls below the guard/);
  });

  it("loading and failure states do not pretend to have data", () => {
    const { rerender } = render(<ModelPanel meta={undefined} health={null} />);
    expect(screen.getByLabelText("Loading model information")).toHaveAttribute("aria-busy", "true");
    rerender(<ModelPanel meta={null} health={null} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/unavailable right now/);
    expect(screen.queryByRole("table")).toBeNull();
  });
});
