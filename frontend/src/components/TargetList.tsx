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

/** One concise reason: the API's first driver without its points prefix, criterion code and source layer
 * (all three stay in the inspector). Falls back to the raw driver text, then to the API `reason`. */
function Reason({ t }: { t: Target }) {
  const raw = t.top_drivers[0];
  const d = raw ? splitDriver(raw) : null;
  if (!d) return <span className="target-reason">{raw ?? t.reason}</span>;
  return (
    <span className="target-reason" title={raw}>
      {titleCase(d.text)} <span className="muted">· {d.component}</span>
    </span>
  );
}

/** The API's tie-break keys for a target in a tie (baseline ranking only); two decimals because the tied
 * Model A percentiles typically differ only in the second decimal (p99.97 vs p99.96). */
function TieBreak({ t }: { t: Target }) {
  const pa = t.tiebreak_model_A_percentile;
  const sd = t.tiebreak_refit_pct_std;
  if (pa == null || sd == null) return null;
  return (
    <span className="small num tie-break">
      Tie broken by Model A p{pa.toFixed(2)} · refit spread &plusmn;{sd.toFixed(2)}
    </span>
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
  const anyExact = groups.some((g) => g.exact);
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
      {note && (
        <p className="tie-note small" role="note">
          {note}
          {anyExact && ready?.ranking && (
            <> Order within a tie follows the ranking rule, not a difference in score: <em>{ready.ranking}</em>. Each
              tied card shows its tie-break values.</>
          )}
        </p>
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
        <ol className="targets">
          {state.targets.map((t) => (
            <li key={t.cell_id}>
              <button
                type="button"
                className={t.cell_id === selectedCellId ? "target selected" : "target"}
                aria-current={t.cell_id === selectedCellId ? "true" : undefined}
                aria-label={`Target ${t.rank}, score ${fmtScore(t.score)}, ${t.confidence} confidence, ` +
                  `${fmtKm(t.dist_any_deposit_km)} from known deposits. Zoom to and explain.`}
                onClick={() => onSelect(t)}
              >
                <span className="rank">{t.rank}</span>
                <span className="target-body">
                  <span className="target-line">
                    <strong className="num target-score">{fmtScore(t.score)}</strong>
                    <span className={`badge ${t.confidence}`}>{t.confidence}</span>
                  </span>
                  <span className="small num target-dist">{fmtKm(t.dist_any_deposit_km)} from known deposits</span>
                  <Reason t={t} />
                  {inExactTie(t.rank) && <TieBreak t={t} />}
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
