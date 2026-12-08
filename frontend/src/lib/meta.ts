import type { Meta } from "../api/client";

/** One row of /meta.validation.metrics. Metric values may be absent for a method; CIs arrive as strings. */
export interface MetricRow {
  method: string;
  nPosCells?: number;
  auc?: number;
  aucCi?: string;
  cap5?: number;
  cap5Ci?: string;
  cap10?: number;
  cap10Ci?: string;
  cap20?: number;
  cap20Ci?: string;
  meanFoldAuc?: number;
  worstFoldAuc?: number;
}

export interface Candidate {
  name: string;
  delta?: number;
  ci?: [number, number];
  qualifies: boolean;
  failedChecks: string[];
}

export interface Validation {
  servedModel?: string;
  method?: string;
  selectionMetric?: string;
  primaryMetric?: string;
  nDeposits?: number;
  nPositiveCells?: number;
  gaCaveat?: string;
  report?: string;
  rule?: string;
  selected?: string;
  candidates: Candidate[];
  metrics: MetricRow[];
}

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj | undefined => (v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : undefined);
const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : undefined);
const str = (v: unknown) => (typeof v === "string" && v.length > 0 ? v : undefined);

/** Read the untyped /meta.validation dict defensively: unknown or missing fields become undefined, never throw.
 * Returns null when there is no validation block at all. */
export function parseValidation(meta: Pick<Meta, "validation"> | null | undefined): Validation | null {
  const v = obj(meta?.validation);
  if (!v) return null;
  const sel = obj(v.selection);
  const cands = obj(sel?.candidates) ?? {};
  return {
    servedModel: str(v.served_model),
    method: str(v.method),
    selectionMetric: str(v.selection_metric),
    primaryMetric: str(v.primary_metric),
    nDeposits: num(v.n_deposits_tested),
    nPositiveCells: num(v.n_positive_cells_tested),
    gaCaveat: str(v.ga_caveat),
    report: str(v.report),
    rule: str(sel?.rule),
    selected: str(sel?.selected),
    candidates: Object.entries(cands).map(([name, c]) => {
      const o = obj(c) ?? {};
      const ci = Array.isArray(o.ci_95) && o.ci_95.length === 2 && o.ci_95.every((x) => num(x) !== undefined)
        ? (o.ci_95 as [number, number]) : undefined;
      return { name, delta: num(o.delta_mean_fold_auc), ci, qualifies: o.qualifies === true,
        failedChecks: Array.isArray(o.failed_checks) ? o.failed_checks.map(String) : [] };
    }),
    metrics: (Array.isArray(v.metrics) ? v.metrics : []).flatMap((r) => {
      const o = obj(r);
      const method = str(o?.method);
      if (!o || !method) return [];
      return [{
        method, nPosCells: num(o.n_pos_cells), auc: num(o.auc), aucCi: str(o.auc_ci),
        cap5: num(o["capture@5"]), cap5Ci: str(o["capture@5_ci"]),
        cap10: num(o["capture@10"]), cap10Ci: str(o["capture@10_ci"]),
        cap20: num(o["capture@20"]), cap20Ci: str(o["capture@20_ci"]),
        meanFoldAuc: num(o.mean_fold_auc), worstFoldAuc: num(o.worst_fold_auc),
      }];
    }),
  };
}

/** Display names for method keys; unknown keys are shown as they are. */
export const METHOD_LABELS: Record<string, string> = {
  baseline: "Baseline (label-free)",
  model_A: "Model A (comparison)",
  model_B: "Model B (comparison)",
  model_PUBAG: "PU bagging (experimental)",
  GA_comprehensive: "GA comprehensive assessment",
  GA_coverage: "GA consistently-mapped assessment",
};
export const methodLabel = (k: string) => METHOD_LABELS[k] ?? k;
export const isGa = (k: string) => k.startsWith("GA_");

/** Plain wording for the selection protocol's check ids; unknown ids are shown as they are. */
const CHECK_LABELS: Record<string, string> = {
  min_improvement: "gain in mean-fold AUC below the required minimum",
  ci_lower_above_zero: "95 % CI of the gain does not exclude zero",
  worst_fold_guard: "worst fold falls below the guard",
  layer_level_attribution: "no exact layer-level attribution (explanations could not be faithful)",
};
export const checkLabel = (k: string) => CHECK_LABELS[k] ?? k;
