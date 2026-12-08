import { Fragment, useRef } from "react";
import type { Health, Meta } from "../api/client";
import { type Candidate, type MetricRow, type Validation, checkLabel, isGa, methodLabel, parseValidation }
  from "../lib/meta";

const pct = (v?: number) => (v === undefined ? "–" : `${Math.round(v * 100)}%`);
const auc = (v?: number) => (v === undefined ? "–" : v.toFixed(2));
const ci = (s?: string) => (s ? <span className="muted"> {s}</span> : null);
const signed = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(3)}`;

/** Plain sentences for why the served model was kept, built only from the selection metadata. */
export function selectionSummary(v: Validation, served: string): string[] {
  const out: string[] = [];
  const better = v.candidates.filter((c) => !c.qualifies && c.delta !== undefined && c.delta > 0);
  const notBetter = v.candidates.filter((c) => !c.qualifies && !(c.delta !== undefined && c.delta > 0));
  const qualifying = v.candidates.filter((c) => c.qualifies);
  if (qualifying.length === 0 && v.candidates.length > 0) {
    out.push(`No comparison model met the selection rule, so the ${methodLabel(served).toLowerCase()} is served.`);
  }
  for (const c of better) {
    out.push(`${methodLabel(c.name)} scored higher on mean-fold AUC (${signed(c.delta!)}) but was not selected: ` +
      `${c.failedChecks.map(checkLabel).join("; ") || "it did not meet the rule"}.`);
  }
  if (notBetter.length > 0) {
    out.push(`${notBetter.map((c) => methodLabel(c.name)).join(" and ")} did not improve mean-fold AUC.`);
  }
  for (const c of qualifying) out.push(`${methodLabel(c.name)} met the selection rule.`);
  return out;
}

function FullTable({ rows }: { rows: MetricRow[] }) {
  return (
    <table className="evidence-table metrics full">
      <caption className="small">
        All values from spatial block cross-validation; brackets are 95 % confidence intervals.
      </caption>
      <thead>
        <tr>
          <th scope="col">Method</th><th scope="col">Positive cells</th>
          <th scope="col">Capture@5</th><th scope="col">Capture@10</th><th scope="col">Capture@20</th>
          <th scope="col">Pooled AUC</th><th scope="col">Mean-fold AUC</th><th scope="col">Worst-fold AUC</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.method} className={isGa(r.method) ? "ga" : undefined}>
            <th scope="row">{methodLabel(r.method)}{isGa(r.method) && " *"}</th>
            <td>{r.nPosCells ?? "–"}</td>
            <td>{pct(r.cap5)}{ci(r.cap5Ci)}</td>
            <td>{pct(r.cap10)}{ci(r.cap10Ci)}</td>
            <td>{pct(r.cap20)}{ci(r.cap20Ci)}</td>
            <td>{auc(r.auc)}{ci(r.aucCi)}</td>
            <td>{auc(r.meanFoldAuc)}</td>
            <td>{auc(r.worstFoldAuc)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Candidates({ cands }: { cands: Candidate[] }) {
  return (
    <table className="evidence-table">
      <caption className="small">Gain in mean-fold AUC over the served score, with 95 % CI.</caption>
      <thead><tr><th scope="col">Candidate</th><th scope="col">Gain</th><th scope="col">Outcome</th></tr></thead>
      <tbody>
        {cands.map((c) => (
          <tr key={c.name}>
            <th scope="row">{methodLabel(c.name)}</th>
            <td className="num">
              {c.delta === undefined ? "–" : signed(c.delta)}
              {c.ci && <span className="muted"> [{c.ci[0].toFixed(3)}, {c.ci[1].toFixed(3)}]</span>}
            </td>
            <td className="outcome">
              {c.qualifies ? "qualifies" : (
                <>not selected{c.failedChecks.length > 0 && ": "}{c.failedChecks.map(checkLabel).join("; ")}</>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Read-only model overview from /meta (validation, selection) and /health (loaded versions); details on request.
 * `meta` undefined = loading, null = failed; the rest of the app does not depend on it. */
export function ModelPanel({ meta, health }: { meta: Meta | null | undefined; health: Health | null }) {
  const dialog = useRef<HTMLDialogElement>(null);
  if (meta === undefined) {
    return <div aria-busy="true" aria-label="Loading model information"><div className="skeleton block" /></div>;
  }
  const v = parseValidation(meta);
  if (meta === null || v === null) {
    return (
      <p role="alert" className="error">
        Model and validation information is unavailable right now. The map, targets and explanations still work.
      </p>
    );
  }
  const served = v.servedModel ?? meta.primary_score;
  const versions = health?.model_versions ?? meta.model_versions;
  const main = v.metrics.find((r) => r.method === served);
  const cells = v.nPositiveCells ?? main?.nPosCells;
  const ga = v.metrics.some((r) => isGa(r.method));
  const openTable = () => {
    const d = dialog.current;
    if (!d) return;
    if (typeof d.showModal === "function") d.showModal();
    else d.setAttribute("open", ""); // jsdom and very old browsers
  };
  const closeTable = () => {
    const d = dialog.current;
    if (d && typeof d.close === "function") d.close();
    else d?.removeAttribute("open");
  };
  return (
    <section aria-labelledby="model-h" className="pane model">
      <h2 id="model-h" className="sr-only">Model &amp; validation</h2>

      <p className="model-name"><strong>{methodLabel(served)}</strong> <span className="muted">· active model</span></p>
      {served === "baseline" && (
        <p className="small">
          Combines evidence for four mineral-system components (source, energy, pathway, deposition) using fixed
          geological rules. It is not trained on deposit locations.
        </p>
      )}

      {main && (
        <div className="stats">
          <div className="stat">
            <span className="stat-value num">{pct(main.cap10)}</span>
            <span className="stat-label">
              capture at 10 % of area: share of the {cells ?? "–"} cells containing known IOCG deposits that rank in the
              top 10 % of the region
            </span>
          </div>
          <div className="stat">
            <span className="stat-value num">{auc(main.auc)}</span>
            <span className="stat-label">pooled spatial ROC-AUC (out-of-fold)</span>
          </div>
        </div>
      )}
      {(v.nDeposits !== undefined || cells !== undefined) && (
        <p className="small">
          Evaluated with spatial cross-validation on {v.nDeposits ?? "–"} known IOCG deposits in {cells ?? "–"} cells.
        </p>
      )}

      {v.candidates.length > 0 && (
        <>
          <h3>Why this model is served</h3>
          <ul className="reasons small">
            {selectionSummary(v, served).map((s) => <li key={s}>{s}</li>)}
          </ul>
        </>
      )}

      <h3>Limitations</h3>
      <ul className="reasons small">
        <li>Cells without a known deposit are unlabelled, not confirmed barren, so AUC is biased; capture rate is the
          primary metric.</li>
        {v.nDeposits !== undefined && <li>Only {v.nDeposits} known deposits: confidence intervals are wide.</li>}
        {v.gaCaveat && <li>{v.gaCaveat}</li>}
      </ul>

      <div className="more">
        <details className="disclosure">
          <summary>Compare models</summary>
          <table className="evidence-table metrics">
            <caption className="small">Capture@10 and pooled out-of-fold AUC on the same folds and deposits.</caption>
            <thead>
              <tr><th scope="col">Method</th><th scope="col">Capture@10</th><th scope="col">AUC (pooled)</th></tr>
            </thead>
            <tbody>
              {v.metrics.map((r) => (
                <tr key={r.method} className={isGa(r.method) ? "ga" : undefined}>
                  <th scope="row">{methodLabel(r.method)}{isGa(r.method) && " *"}</th>
                  <td>{pct(r.cap10)}</td>
                  <td>{auc(r.auc)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {ga && v.gaCaveat && <p className="small">* {v.gaCaveat}</p>}
        </details>

        <details className="disclosure">
          <summary>Detailed validation</summary>
          <dl className="kv small defs">
            <dt>Capture@x</dt>
            <dd>Share of the {cells ?? "–"} positive cells ranked within the top x % of the area (ties counted at their
              expected share). The exploration metric.</dd>
            <dt>Pooled AUC</dt>
            <dd>ROC-AUC over all out-of-fold predictions together.</dd>
            <dt>Mean-fold AUC</dt>
            <dd>Average of the per-fold AUCs. The model-selection metric.</dd>
            <dt>Worst-fold AUC</dt>
            <dd>The lowest single fold: how badly the ranking can transfer to an unseen area.</dd>
          </dl>
          <button type="button" className="ask-link" onClick={openTable}>Open full validation table</button>
          <p className="small">Success-rate curves, ablations and the failure analysis are in REPORT.md
            {v.report && <> and <code>{v.report}</code></>}.</p>
        </details>

        <details className="disclosure">
          <summary>Model selection and methodology</summary>
          <dl className="kv small">
            {v.method && (<><dt>Validation</dt><dd>{v.method}</dd></>)}
            {v.selectionMetric && (<><dt>Selection metric</dt><dd>{v.selectionMetric}</dd></>)}
            {v.rule && (<><dt>Selection rule</dt><dd>{v.rule}</dd></>)}
          </dl>
          {v.candidates.length > 0 && <Candidates cands={v.candidates} />}
          <h4>Model versions</h4>
          <dl className="kv small">
            {Object.entries(versions).map(([k, ver]) => (
              <Fragment key={k}><dt>{methodLabel(k)}</dt><dd><code>{ver}</code></dd></Fragment>
            ))}
          </dl>
        </details>
      </div>

      <dialog ref={dialog} className="wide-dialog" aria-labelledby="full-table-h">
        <div className="pane-head">
          <h2 id="full-table-h">Full validation results</h2>
          <button type="button" className="link" onClick={closeTable}>Close</button>
        </div>
        <FullTable rows={v.metrics} />
        {ga && v.gaCaveat && <p className="small">* {v.gaCaveat}</p>}
      </dialog>
    </section>
  );
}
