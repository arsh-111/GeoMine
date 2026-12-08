import type { Explanation } from "../../api/client";
import { COMPONENTS, fmtKm, fmtPointsLost, titleCase } from "../../lib/format";

/** "Inspect evidence": component evidence and points lost in separately labelled columns, the drivers with
 * their original attribution text, coverage layers, distances, criterion identifiers and the cell id. */
export function EvidenceDetails({ d }: { d: Explanation }) {
  const cov = d.coverage;
  const criteria = Object.keys(d.decomposition.layer_points);
  return (
    <details className="disclosure">
      <summary>Inspect evidence</summary>
      <table className="evidence-table num">
        <caption className="small">
          Evidence is the component value on a 0–1 scale. Points lost is how far that component pulls the score
          below 100; the two use different scales.
        </caption>
        <thead>
          <tr><th scope="col">Component</th><th scope="col">Evidence (0–1)</th><th scope="col">Points lost</th></tr>
        </thead>
        <tbody>
          {COMPONENTS.map((c) => (
            <tr key={c}>
              <th scope="row">{titleCase(c)}</th>
              <td>{d.components[c].toFixed(2)}</td>
              <td>{fmtPointsLost(d.decomposition.deductions[c])}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h4>Drivers with attribution</h4>
      <ol className="drivers-raw small">
        {d.drivers.map((dr) => <li key={`${dr.kind}-${dr.name}`}>{dr.text}</li>)}
      </ol>

      <h4>Coverage</h4>
      <dl className="kv">
        <dt>Missing layers</dt>
        <dd>{cov.missing_layers.length ? cov.missing_layers.join(", ") : "none"}</dd>
        <dt>Thin layers</dt>
        <dd>{cov.thin_layers.length ? cov.thin_layers.join(", ") : "none"}</dd>
        <dt>Nearest known IOCG deposit</dt>
        <dd className="num">{fmtKm(cov.dist_known_iocg_km)}</dd>
        <dt>Nearest known deposit (any)</dt>
        <dd className="num">{fmtKm(cov.dist_any_deposit_km)}</dd>
        {cov.offshore && (
          <>
            <dt>Offshore</dt>
            <dd>yes</dd>
          </>
        )}
        <dt>Criteria adding points</dt>
        <dd>{criteria.length ? criteria.join(", ") : "none"}</dd>
        <dt>Cell</dt>
        <dd><code>{d.cell_id}</code></dd>
      </dl>
    </details>
  );
}
