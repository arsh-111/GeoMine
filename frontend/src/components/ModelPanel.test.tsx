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

describe("ModelPanel (model overview)", () => {
  it("default view: active model, capture@10 with its cell denominator, pooled AUC, deposits and cells", () => {
    render(<ModelPanel meta={meta} health={health} />);
    expect(screen.getByText("Baseline (label-free)", { selector: "strong" })).toBeVisible();
    expect(screen.getByText(/not trained on deposit locations/)).toBeVisible();
    const stats = document.querySelector(".stats") as HTMLElement;
    expect(within(stats).getByText("72%")).toBeVisible();
    // capture is a share of positive CELLS (25), not of deposits (28)
    expect(within(stats).getByText(/share of the 25 cells containing known IOCG deposits/)).toBeVisible();
    expect(within(stats).getByText("0.90")).toBeVisible();
    expect(within(stats).getByText(/pooled spatial ROC-AUC/)).toBeVisible();
    expect(screen.getByText(/on 28 known IOCG deposits in 25 cells/)).toBeVisible();
    // detail is out of the default view
    expect(screen.getByText(health.model_versions.baseline!)).not.toBeVisible();
    expect(screen.getByRole("table", { name: /Capture@10 and pooled out-of-fold AUC/ })).not.toBeVisible();
  });

  it("states the selection result accurately: Model B scored higher but lacks layer-level attribution", () => {
    render(<ModelPanel meta={meta} health={health} />);
    expect(screen.getByText(/No comparison model met the selection rule/)).toBeVisible();
    expect(screen.getByText(
      "Model B (comparison) scored higher on mean-fold AUC (+0.029) but was not selected: no exact layer-level " +
      "attribution (explanations could not be faithful).")).toBeVisible();
    expect(screen.getByText(/Model A \(comparison\) and PU bagging \(experimental\) did not improve mean-fold AUC/))
      .toBeVisible();
    expect(screen.queryByText(/outperforms/i)).toBeNull();
  });

  it("keeps the PU, small-sample and GA limitations visible", () => {
    render(<ModelPanel meta={meta} health={health} />);
    expect(screen.getByText(/unlabelled, not confirmed barren, so AUC is biased/)).toBeVisible();
    expect(screen.getByText(/Only 28 known deposits: confidence intervals are wide/)).toBeVisible();
    expect(screen.getByText(meta.validation.ga_caveat as string)).toBeVisible();
  });

  it("'Compare models' lists every method with capture@10 and pooled AUC, GA marked", async () => {
    render(<ModelPanel meta={meta} health={health} />);
    await userEvent.click(screen.getByText("Compare models"));
    const t = screen.getByRole("table", { name: /Capture@10 and pooled out-of-fold AUC/ });
    expect(t).toBeVisible();
    expect(within(t).getAllByRole("row")).toHaveLength(7);
    expect(within(t).getByRole("row", { name: /^Model B/ })).toHaveTextContent("76%0.93");
    expect(within(t).getByRole("row", { name: /GA consistently-mapped assessment \*/ })).toBeVisible();
  });

  it("'Detailed validation' defines the four metrics and opens the full table in a wider dialog", async () => {
    render(<ModelPanel meta={meta} health={health} />);
    await userEvent.click(screen.getByText("Detailed validation"));
    expect(screen.getByText(/Average of the per-fold AUCs\. The model-selection metric\./)).toBeVisible();
    expect(screen.getByText(/ROC-AUC over all out-of-fold predictions together/)).toBeVisible();
    expect(screen.getByText(/The lowest single fold/)).toBeVisible();
    const dialog = screen.getByRole("dialog", { hidden: true });
    expect(dialog).not.toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Open full validation table" }));
    expect(dialog).toBeVisible();
    const full = within(dialog).getByRole("table", { name: /spatial block cross-validation/ });
    const row = within(full).getByRole("row", { name: /^Baseline/ });
    expect(row).toHaveTextContent("25");
    expect(row).toHaveTextContent("60% [0.23, 0.83]");
    expect(row).toHaveTextContent("72% [0.41, 0.91]");
    expect(row).toHaveTextContent("0.90 [0.80, 0.96]");
    expect(row).toHaveTextContent(/0\.90.*0\.80$/); // mean-fold, worst-fold
    await userEvent.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(dialog).not.toBeVisible();
  });

  it("'Model selection and methodology' holds the rule, CV parameters, failed checks and versions", async () => {
    render(<ModelPanel meta={meta} health={health} />);
    await userEvent.click(screen.getByText("Model selection and methodology"));
    expect(screen.getByText(meta.validation.method as string)).toBeVisible();
    const sel = screen.getByRole("table", { name: /Gain in mean-fold AUC/ });
    expect(within(sel).getByRole("row", { name: /^Model B/ })).toHaveTextContent(
      "+0.029 [0.015, 0.071]not selected: no exact layer-level attribution");
    expect(within(sel).getByRole("row", { name: /^PU bagging/ })).toHaveTextContent(/-0\.034.*worst fold falls below the guard/);
    expect(screen.getByText(health.model_versions.baseline!)).toBeVisible();
  });

  it("loading and failure states do not pretend to have data", () => {
    const { rerender } = render(<ModelPanel meta={undefined} health={null} />);
    expect(screen.getByLabelText("Loading model information")).toHaveAttribute("aria-busy", "true");
    rerender(<ModelPanel meta={null} health={null} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/unavailable right now/);
    expect(screen.queryByRole("table")).toBeNull();
  });
});
