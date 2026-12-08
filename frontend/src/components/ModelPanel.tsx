import type { Health, Meta } from "../api/client";
import { type MetricRow, checkLabel, isGa, methodLabel, parseValidation } from "../lib/meta";

const pct = (v?: number) => (v === undefined ? "–" : `${Math.round(v * 100)}%`);
const auc = (v?: number) => (v === undefined ? "–" : v.toFixed(2));
const ci = (s?: string) => (s ? <span className="muted"> {s}</span> : null);

function Rows({ rows, main }: { rows: MetricRow[]; main: boolean }) {
  return rows.map((r) => (
    <tr key={r.method} className={isGa(r.method) ? "ga" : undefined}>
      <th scope="row">{methodLabel(r.method)}{isGa(r.method) && " *"}</th>
      {main ? (
        <>
          <td>{pct(r.cap10)}{ci(r.cap10Ci)}</td>
          <td>{auc(r.auc)}{ci(r.aucCi)}</td>
        </>
      ) : (
        <>
          <td>{pct(r.cap5)}{ci(r.cap5Ci)}</td>
          <td>{pct(r.cap20)}{ci(r.cap20Ci)}</td>
          <td>{auc(r.meanFoldAuc)}</td>
          <td>{auc(r.worstFoldAuc)}</td>
        </>
      )}
    </tr>
  ));
}

/** Read-only "Model & validation" view of /meta (validation, selection) and /health (loaded versions).
 * `meta` undefined = loading, null = failed; the rest of the app does not depend on it. */
export function ModelPanel({ meta, health }: { meta: Meta | null | undefined; health: Health | null }) {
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
  const ga = v.metrics.some((r) => isGa(r.method));
  return (
    <section aria-labelledby="model-h" className="pane model">
      <h2 id="model-h">Model &amp; validation</h2>

      <h3>Served score</h3>
      <p>
        <strong>{methodLabel(served)}</strong>
        {versions[served] && <> · <code>{versions[served]}</code></>}
      </p>
      <p className="small">{meta.interpretation}</p>

      <h3>How it was tested</h3>
      <dl className="kv">
        {v.method && (<><dt>Method</dt><dd>{v.method}</dd></>)}
        {v.nDeposits !== undefined && (<><dt>Deposits tested</dt><dd className="num">{v.nDeposits}</dd></>)}
        {v.nPositiveCells !== undefined && (<><dt>Positive cells</dt><dd className="num">{v.nPositiveCells}</dd></>)}
        {v.primaryMetric && (<><dt>Primary metric</dt><dd>{v.primaryMetric}</dd></>)}
      </dl>

      <h3>Validation results</h3>
      <table className="evidence-table metrics">
        <caption className="small">
          Capture@10: share of known deposits in the top 10 % of the area. AUC: pooled out-of-fold ROC-AUC. Brackets:
          95 % confidence interval.
        </caption>
        <thead>
          <tr><th scope="col">Method</th><th scope="col">Capture@10</th><th scope="col">AUC (pooled)</th></tr>
        </thead>
        <tbody><Rows rows={v.metrics} main /></tbody>
      </table>
      <details className="disclosure">
        <summary>More metrics</summary>
        <table className="evidence-table metrics">
          <caption className="small">
            Mean-fold AUC averages the per-fold AUCs (the selection metric); worst-fold AUC is the lowest single fold.
            Both differ from the pooled AUC above.
          </caption>
          <thead>
            <tr>
              <th scope="col">Method</th><th scope="col">Capture@5</th><th scope="col">Capture@20</th>
              <th scope="col">Mean-fold AUC</th><th scope="col">Worst-fold AUC</th>
            </tr>
          </thead>
          <tbody><Rows rows={v.metrics} main={false} /></tbody>
        </table>
      </details>
      {ga && v.gaCaveat && <p className="small">* {v.gaCaveat}</p>}

      {v.candidates.length > 0 && (
        <>
          <h3>Why {methodLabel(v.selected ?? served)} is served</h3>
          {v.rule && <p className="small">Rule: {v.rule}</p>}
          <table className="evidence-table">
            <caption className="small">Gain in mean-fold AUC over the served score, with 95 % CI.</caption>
            <thead>
              <tr><th scope="col">Candidate</th><th scope="col">Gain</th><th scope="col">Outcome</th></tr>
            </thead>
            <tbody>
              {v.candidates.map((c) => (
                <tr key={c.name}>
                  <th scope="row">{methodLabel(c.name)}</th>
                  <td className="num">
                    {c.delta === undefined ? "–" : `${c.delta >= 0 ? "+" : ""}${c.delta.toFixed(3)}`}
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
        </>
      )}

      <h3>Limitations</h3>
      <ul className="reasons small">
        {v.primaryMetric && <li>Primary metric: {v.primaryMetric}.</li>}
        {v.nDeposits !== undefined && (
          <li>Results rest on {v.nDeposits} known deposits, so the confidence intervals are wide.</li>
        )}
        {v.gaCaveat && <li>{v.gaCaveat}</li>}
        <li>Success-rate curves, ablations and the failure analysis are in REPORT.md
          {v.report && <> and <code>{v.report}</code></>}.</li>
      </ul>
    </section>
  );
}
