import type { Explanation } from "../../api/client";

/** Reliability is part of the overview, never inside a disclosure: the badge plus every reason the API returns.
 * "No reliability flags" only when the API returned neither reasons nor flags. */
export function ReliabilityBlock({ coverage }: { coverage: Explanation["coverage"] }) {
  const { confidence, reasons, flags } = coverage;
  return (
    <section className={`reliability ${confidence}`} aria-labelledby="reliability-h">
      <div className="reliability-head">
        <h3 id="reliability-h">Reliability</h3>
        <span className={`badge ${confidence}`} aria-label={`Confidence ${confidence}`}>{confidence} confidence</span>
      </div>
      {reasons.length > 0 ? (
        <ul className="reasons">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      ) : flags.length > 0 ? (
        <p className="small">Flags: {flags.join(", ")}</p>
      ) : (
        <p className="small">No reliability flags for this cell.</p>
      )}
      <p className="small reliability-note">
        Describes data coverage and model agreement for this cell; it is not a probability.
      </p>
    </section>
  );
}
