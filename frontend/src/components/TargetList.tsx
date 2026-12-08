import { useState } from "react";
import type { Target } from "../api/client";
import { errorMessage, fmtKm, fmtScore, splitDriver, titleCase } from "../lib/format";
import { tieGroups, tieNote } from "../lib/targets";

export type TargetsState =
  | { status: "loading" }
  | { status: "ready"; targets: Target[]; ranking?: string; minSeparationKm?: number }
  | { status: "error"; error: unknown };

export interface TargetListProps {
  state: TargetsState;
  onSearch: (n: number, minKm: number) => void;
  onSelect: (t: Target) => void;
  selectedCellId?: string;
  initialN?: number;
  initialMinKm?: number;
}

/** One-line geological reason: the API's first driver in plain words (points prefix, criterion code and source
 * layer removed; the full text stays in the Location inspector). Falls back to the raw text, then the API reason. */
export function targetReason(t: Target): string {
  const raw = t.top_drivers[0];
  if (!raw) return t.reason;
  const d = splitDriver(raw);
  return d ? `${titleCase(d.text)} (${d.component})` : raw;
}

/** "How are they ordered?": the API's ranking rule verbatim plus the tie-break values of tied targets.
 * Two decimals: tied Model A percentiles often differ only there (p99.97 vs p99.96). */
function TieBreaks({ targets, ranking, tied }: { targets: Target[]; ranking?: string; tied: (r: number) => boolean }) {
  const rows = targets.filter((t) => tied(t.rank) && t.tiebreak_model_A_percentile != null
    && t.tiebreak_refit_pct_std != null);
  return (
    <details className="tie-details">
      <summary>How are they ordered?</summary>
      {ranking && <p className="small">Ranking rule: <em>{ranking}</em>.</p>}
      {rows.length > 0 && (
        <table className="evidence-table num">
          <caption className="small">Tie-break values (higher Model A percentile first, then lower refit spread)</caption>
          <thead>
            <tr><th scope="col">#</th><th scope="col">Model A percentile</th><th scope="col">Refit spread</th></tr>
          </thead>
          <tbody>
            {rows.map((t) => (
              <tr key={t.cell_id}>
                <th scope="row">{t.rank}</th>
                <td>p{t.tiebreak_model_A_percentile!.toFixed(2)}</td>
                <td>&plusmn;{t.tiebreak_refit_pct_std!.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </details>
  );
}

export function TargetList({ state, onSearch, onSelect, selectedCellId, initialN = 10, initialMinKm = 10 }:
  TargetListProps) {
  const [n, setN] = useState(initialN);
  const [minKm, setMinKm] = useState(initialMinKm);
  const [applied, setApplied] = useState({ n: initialN, minKm: initialMinKm });
  const ready = state.status === "ready" ? state : null;
  const note = ready ? tieNote(ready.targets) : null;
  const groups = ready ? tieGroups(ready.targets) : [];
  const inExactTie = (rank: number) => groups.some((g) => g.exact && rank >= g.first && rank <= g.last);
  return (
    <section aria-labelledby="targets-h" className="pane">
      <h2 id="targets-h" className="sr-only">Top targets</h2>
      <details className="filters">
        <summary>
          Filters: {applied.n} targets · at least {applied.minKm} km from known deposits
        </summary>
        <form
          className="target-form"
          onSubmit={(e) => {
            e.preventDefault();
            setApplied({ n, minKm });
            onSearch(n, minKm);
          }}
        >
          <label>
            Number of targets
            <input type="number" min={1} max={50} value={n} onChange={(e) => setN(Number(e.target.value))} />
          </label>
          <label>
            Minimum distance from known deposits (km)
            <input type="number" min={0} max={500} value={minKm} onChange={(e) => setMinKm(Number(e.target.value))} />
          </label>
          <button type="submit">Update</button>
        </form>
        <p className="small">
          Ranked by baseline score, at least {ready?.minSeparationKm ?? 20} km apart, offshore cells excluded. The
          distance filter is applied after scoring.
        </p>
      </details>
      {note && ready && (
        <div className="tie-note small" role="note">
          <p>{note}</p>
          {groups.some((g) => g.exact) && (
            <TieBreaks targets={ready.targets} ranking={ready.ranking} tied={inExactTie} />
          )}
        </div>
      )}
      {state.status === "loading" && (
        <ul aria-busy="true" aria-label="Loading targets">
          {[0, 1, 2].map((i) => <li key={i} className="skeleton line" />)}
        </ul>
      )}
      {state.status === "error" && <p role="alert" className="error">{errorMessage(state.error)}</p>}
      {state.status === "ready" && state.targets.length === 0 && (
        <p>No target matches these filters. Try a smaller distance from known deposits.</p>
      )}
      {state.status === "ready" && state.targets.length > 0 && (
        <>
          <div className="target-head small" aria-hidden="true">
            <span>#</span><span>Score</span><span>Reliability</span><span>From known</span>
          </div>
          <ol className="targets">
            {state.targets.map((t) => {
              const reason = targetReason(t);
              return (
                <li key={t.cell_id}>
                  <button
                    type="button"
                    className={t.cell_id === selectedCellId ? "target selected" : "target"}
                    aria-current={t.cell_id === selectedCellId ? "true" : undefined}
                    aria-label={`Target ${t.rank}, score ${fmtScore(t.score)}, ${t.confidence} confidence, ` +
                      `${fmtKm(t.dist_any_deposit_km)} from known deposits. Zoom to and explain.`}
                    aria-describedby={`reason-${t.cell_id}`}
                    title={reason}
                    onClick={() => onSelect(t)}
                  >
                    <span className="rank">{t.rank}</span>
                    <strong className="num target-score">{fmtScore(t.score)}</strong>
                    <span className={`badge ${t.confidence}`}>{t.confidence}</span>
                    <span className="num target-dist">{fmtKm(t.dist_any_deposit_km)}</span>
                    <span id={`reason-${t.cell_id}`} className="sr-only">{reason}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </section>
  );
}
