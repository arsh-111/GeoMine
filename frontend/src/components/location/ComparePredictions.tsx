import type { Explanation } from "../../api/client";
import { fmtPercentile } from "../../lib/format";

/** "Compare predictions": data-driven comparison models, GA reference values and their caveats. None of these
 * is the served score. */
export function ComparePredictions({ d }: { d: Explanation }) {
  const ga = d.reference.ga_potential;
  const pu = d.ml.model_PUBAG;
  return (
    <details className="disclosure">
      <summary>Compare predictions</summary>
      <dl className="kv num">
        <dt>Baseline (served)</dt>
        <dd>{fmtPercentile(d.percentile)}</dd>
        <dt>Model A (comparison)</dt>
        <dd>{fmtPercentile(d.ml.model_A.percentile)}</dd>
        <dt>Model B (comparison)</dt>
        <dd>{fmtPercentile(d.ml.model_B.percentile)}</dd>
        {pu && (
          <>
            <dt>PU bagging (experimental)</dt>
            <dd>{fmtPercentile(pu.percentile)}</dd>
          </>
        )}
        <dt>Model A refit spread</dt>
        <dd>&plusmn;{d.ml.uncertainty.refit_pct_std.toFixed(1)} percentile pts</dd>
        {pu?.ensemble_disagreement && (
          <>
            <dt>PU member disagreement</dt>
            <dd>&plusmn;{pu.ensemble_disagreement.member_percentile_std.toFixed(1)} percentile pts</dd>
          </>
        )}
      </dl>
      <p className="small">{d.ml.note}</p>
      <p className="small">{d.ml.uncertainty.note}</p>
      {pu?.ensemble_disagreement && <p className="small">{pu.ensemble_disagreement.note}</p>}
      {pu?.top_drivers && (
        <>
          <h4>PU bagging drivers (contributions vs a reference cell, not causes)</h4>
          <ol className="pu-drivers small">
            {pu.top_drivers.map((t) => <li key={t}>{t}</li>)}
          </ol>
        </>
      )}

      <h4>GA reference (read-only, not used in scoring)</h4>
      <dl className="kv num">
        <dt>GA comprehensive</dt>
        <dd>{ga.comprehensive.final.toFixed(3)}</dd>
        <dt>GA consistently-mapped</dt>
        <dd>{ga.consistently_mapped.final.toFixed(3)}</dd>
      </dl>
      <p className="small">{d.reference.note}</p>
    </details>
  );
}
