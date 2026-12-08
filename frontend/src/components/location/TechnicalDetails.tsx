import type { Explanation } from "../../api/client";
import { fmtPercentile } from "../../lib/format";

/** "Technical details" (collapsed): exact decomposition, layer-level points, GA reference, comparison models
 * and provenance. Everything here is API data shown as returned. */
export function TechnicalDetails({ d }: { d: Explanation }) {
  const ga = d.reference.ga_potential;
  const pu = d.ml.model_PUBAG;
  const points = Object.entries(d.decomposition.layer_points).sort((a, b) => b[1] - a[1]);
  return (
    <details className="disclosure">
      <summary>Technical details</summary>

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

      <h4>GA reference (read-only, not used in scoring)</h4>
      <dl className="kv num">
        <dt>GA comprehensive</dt>
        <dd>{ga.comprehensive.final.toFixed(3)}</dd>
        <dt>GA consistently-mapped</dt>
        <dd>{ga.consistently_mapped.final.toFixed(3)}</dd>
      </dl>
      <p className="small">{d.reference.note}</p>

      <h4>Comparison models</h4>
      <dl className="kv num">
        <dt>Model A (comparison)</dt>
        <dd>{fmtPercentile(d.ml.model_A.percentile)}</dd>
        <dt>Model B (comparison)</dt>
        <dd>{fmtPercentile(d.ml.model_B.percentile)}</dd>
        <dt>Model A refit spread</dt>
        <dd>&plusmn;{d.ml.uncertainty.refit_pct_std.toFixed(1)} percentile pts</dd>
        {pu && (
          <>
            <dt>PU bagging (experimental)</dt>
            <dd>{fmtPercentile(pu.percentile)}</dd>
            {pu.ensemble_disagreement && (
              <>
                <dt>PU member disagreement</dt>
                <dd>&plusmn;{pu.ensemble_disagreement.member_percentile_std.toFixed(1)} percentile pts</dd>
              </>
            )}
          </>
        )}
      </dl>
      <p className="small">{d.ml.uncertainty.note}</p>
      {pu?.top_drivers && (
        <>
          <p className="small">PU bagging drivers (contributions vs a reference cell, not causes):</p>
          <ol className="pu-drivers small">
            {pu.top_drivers.map((t) => <li key={t}>{t}</li>)}
          </ol>
          {pu.ensemble_disagreement && <p className="small">{pu.ensemble_disagreement.note}</p>}
        </>
      )}
      <p className="small">{d.ml.note}</p>

      <h4>Provenance</h4>
      <dl className="kv small">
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
        <dt>Attribution (models)</dt>
        <dd>{d.ml.model_A.attribution}{pu ? `; PU bagging: ${pu.attribution}` : ""}</dd>
      </dl>
    </details>
  );
}
