import type { Explanation } from "../../api/client";

/** "Advanced technical details" (collapsed): exact decomposition, layer-level points, identifiers, model
 * versions and attribution methods, shown as the API returns them. */
export function TechnicalDetails({ d }: { d: Explanation }) {
  const pu = d.ml.model_PUBAG;
  const points = Object.entries(d.decomposition.layer_points).sort((a, b) => b[1] - a[1]);
  return (
    <details className="disclosure">
      <summary>Advanced technical details</summary>

      <h4>Score decomposition</h4>
      <p className="small"><code>{d.decomposition.identity ?? "score = 100 - sum(deductions)"}</code></p>
      <dl className="kv num">
        <dt>No-evidence floor</dt>
        <dd>{d.decomposition.floor_score.toFixed(1)}</dd>
      </dl>
      <table className="evidence-table num">
        <caption className="small">Layer-level points (criteria that add to the floor)</caption>
        <thead><tr><th scope="col">Criterion</th><th scope="col">Points</th></tr></thead>
        <tbody>
          {points.map(([k, v]) => (
            <tr key={k}><th scope="row">{k}</th><td>{v.toFixed(1)}</td></tr>
          ))}
        </tbody>
      </table>

      <h4>Identifiers and provenance</h4>
      <dl className="kv small">
        <dt>Cell</dt>
        <dd><code>{d.cell_id}</code></dd>
        <dt>Served score</dt>
        <dd><code>{d.model_version}</code></dd>
        <dt>Model A</dt>
        <dd><code>{d.ml.model_A.model_version}</code></dd>
        <dt>Model B</dt>
        <dd><code>{d.ml.model_B.model_version}</code></dd>
        {pu && (
          <>
            <dt>PU bagging</dt>
            <dd><code>{pu.model_version}</code></dd>
          </>
        )}
      </dl>

      <h4>Attribution methods</h4>
      <dl className="kv small">
        <dt>Model A / B</dt>
        <dd>{d.ml.model_A.attribution}</dd>
        {pu && (
          <>
            <dt>PU bagging</dt>
            <dd>{pu.attribution}</dd>
          </>
        )}
      </dl>
    </details>
  );
}
