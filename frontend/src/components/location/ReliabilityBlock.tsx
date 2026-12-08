import type { Explanation } from "../../api/client";

/** Reliability in the overview, never behind a disclosure: the category plus every warning the API returns.
 * "No reliability flags" only when the API returned neither reasons nor flags. */
export function ReliabilityBlock({ coverage }: { coverage: Explanation["coverage"] }) {
  const { confidence, reasons, flags } = coverage;
  return (
    <section className={`reliability ${confidence}`} aria-labelledby="reliability-h">
      <h3 id="reliability-h" className="reliability-head">
        <span>Reliability</span>
        <span className={`badge ${confidence}`} aria-label={`Confidence ${confidence}`}>{confidence}</span>
        <span className="muted reliability-def">coverage and model agreement, not a probability</span>
      </h3>
      {reasons.length > 0 ? (
        <ul className="reasons">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      ) : flags.length > 0 ? (
        <p className="small">Flags: {flags.join(", ")}</p>
      ) : (
        <p className="small">No reliability flags for this cell.</p>
      )}
    </section>
  );
}
