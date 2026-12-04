import type { Explanation } from "../api/client";
import { COMPONENTS, RANKING_NOTE, errorMessage, fmtCoord, fmtPercentile, fmtPoints, fmtScore, titleCase }
  from "../lib/format";
import type { SelectionState } from "../state/selection";

function Body({ d }: { d: Explanation }) {
  const ga = d.reference.ga_potential;
  return (
    <>
      <p className="small">
        Cell <code>{d.cell_id}</code> &middot; {fmtCoord(d.lat, d.lon)}
      </p>
      <div className="score-row">
        <div>
          <div className="score" aria-label={`Score ${fmtScore(d.score)} out of 100`}>{fmtScore(d.score)}</div>
          <div className="small">score (0-100)</div>
        </div>
        <div>
          <div className="pct">{fmtPercentile(d.percentile)}</div>
          <div className="small">regional percentile</div>
        </div>
        <span className={`badge ${d.coverage.confidence}`} aria-label={`Confidence ${d.coverage.confidence}`}>
          {d.coverage.confidence} confidence
        </span>
      </div>
      <p className="ranking-note">{RANKING_NOTE}</p>

      <h3>Mineral-system components</h3>
      <ul className="bars">
        {COMPONENTS.map((c) => {
          const v = d.components[c];
          return (
            <li key={c}>
              <span className="bar-label">{titleCase(c)}</span>
              <span className="bar" role="meter" aria-valuemin={0} aria-valuemax={1} aria-valuenow={v}
                    aria-label={`${c} component ${v.toFixed(2)}`}>
                <span className={`fill ${c}`} style={{ width: `${Math.max(v, 0.01) * 100}%` }} />
              </span>
              <span className="bar-val">{v.toFixed(2)}</span>
              <span className="small">{fmtPoints(-d.decomposition.deductions[c])}</span>
            </li>
          );
        })}
      </ul>
      <p className="small">
        Score = 100 &minus; component deductions = {d.decomposition.floor_score.toFixed(1)} (no-evidence floor) + layer
        points.
      </p>

      <h3>Top drivers</h3>
      <ol className="drivers">
        {d.drivers.map((dr) => (
          <li key={`${dr.kind}-${dr.name}`} className={dr.points >= 0 ? "pos" : "neg"}>
            {dr.text}
          </li>
        ))}
      </ol>

      <h3>Coverage &amp; reliability</h3>
      <dl className="kv">
        <dt>Missing layers</dt>
        <dd>{d.coverage.missing_layers.length ? d.coverage.missing_layers.join(", ") : "none"}</dd>
        <dt>Thin layers</dt>
        <dd>{d.coverage.thin_layers.length ? d.coverage.thin_layers.join(", ") : "none"}</dd>
      </dl>
      {d.coverage.reasons.length > 0 ? (
        <ul className="reasons">{d.coverage.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      ) : (
        <p className="small">No reliability flags for this cell.</p>
      )}

      <h3>GA reference (read-only, not used in scoring)</h3>
      <dl className="kv">
        <dt>GA comprehensive</dt>
        <dd>{ga.comprehensive.final.toFixed(3)}</dd>
        <dt>GA consistently-mapped</dt>
        <dd>{ga.consistently_mapped.final.toFixed(3)}</dd>
      </dl>
      <p className="small">{d.reference.note}</p>

      <details>
        <summary>Data-driven comparison (Model A / B)</summary>
        <dl className="kv">
          <dt>Model A</dt>
          <dd>{fmtPercentile(d.ml.model_A.percentile)}</dd>
          <dt>Model B</dt>
          <dd>{fmtPercentile(d.ml.model_B.percentile)}</dd>
          <dt>Model A refit spread</dt>
          <dd>&plusmn;{d.ml.uncertainty.refit_pct_std.toFixed(1)} percentile pts</dd>
        </dl>
        <p className="small">{d.ml.note}</p>
      </details>
      <p className="small">Model version: <code>{d.model_version}</code></p>
    </>
  );
}

export function ExplainPanel({ state }: { state: SelectionState }) {
  return (
    <section aria-labelledby="explain-h" className="card explain" aria-live="polite">
      <h2 id="explain-h">Why this score?</h2>
      {state.status === "idle" && <p>Click the map, pick a target, or focus the map and press Enter.</p>}
      {state.status === "loading" && (
        <div aria-busy="true" aria-label="Loading explanation">
          <div className="skeleton block" />
          <div className="skeleton line" />
          <div className="skeleton line" />
        </div>
      )}
      {state.status === "error" && (
        <p role="alert" className="error">
          {errorMessage(state.error)}
        </p>
      )}
      {state.status === "ready" && <Body d={state.data} />}
    </section>
  );
}
