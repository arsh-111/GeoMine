import { useState } from "react";
import type { Target } from "../api/client";
import { useDialog } from "../lib/dialog";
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

/** API limits for /targets (configs/explanations.yaml max_n; min_km_from_known le=500). */
const MAX_N = 50;
const MAX_KM = 500;

/** One-line geological reason: the API's first driver in plain words (points prefix, criterion code and source
 * layer removed; the full text stays in the Location inspector). Falls back to the raw text, then the API reason. */
export function targetReason(t: Target): string {
  const raw = t.top_drivers[0];
  if (!raw) return t.reason;
  const d = splitDriver(raw);
  return d ? `${titleCase(d.text)} (${d.component})` : raw;
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Ranking method dialog body: selection rules, why scores tie, the API's ranking rule verbatim and the tie-break
 * values of exactly tied targets (two decimals: tied Model A percentiles often differ only there). */
function RankingMethod({ targets, ranking, minSeparationKm, tied }:
  { targets: Target[]; ranking?: string; minSeparationKm?: number; tied: (r: number) => boolean }) {
  const rows = targets.filter((t) => tied(t.rank) && t.tiebreak_model_A_percentile != null
    && t.tiebreak_refit_pct_std != null);
  return (
    <>
      <h3>How targets are selected</h3>
      <p className="small">
        Cells are ranked by the baseline prospectivity score, kept at least {minSeparationKm ?? 20} km apart, and
        offshore cells are excluded. The minimum distance from known deposits is a filter applied after scoring; it
        is not an input to the score.
      </p>
      <h3>Why scores can be identical</h3>
      <p className="small">
        The baseline combines four mineral-system components, each between 0 and 1. Where all four reach full
        evidence, cells reach the top of the 0–100 scale, so many cells can share the same score. Identical scores
        mean identical baseline prospectivity: the order among them is not a difference in prospectivity.
      </p>
      {ranking && (
        <>
          <h3>Ranking rule</h3>
          <p className="small"><code>{ranking}</code></p>
        </>
      )}
      {rows.length > 0 && (
        <>
          <table className="evidence-table num rank-table">
            <caption className="small">Tie-break values of exactly tied targets (higher Model A percentile first,
              then lower refit spread, then cell id)</caption>
            <thead>
              <tr>
                <th scope="col">Target</th><th scope="col">Cell</th><th scope="col">Score</th>
                <th scope="col">Model A percentile</th><th scope="col">Refit spread</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.cell_id}>
                  <th scope="row">{t.rank}</th>
                  <td><code>{t.cell_id}</code></td>
                  <td>{fmtScore(t.score)}</td>
                  <td>p{t.tiebreak_model_A_percentile!.toFixed(2)}</td>
                  <td>&plusmn;{t.tiebreak_refit_pct_std!.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small">
            Model A is a comparison model; its percentile and refit spread are used only to order tied cells. They are
            not part of the baseline score and are not probabilities. Small differences between them should not be
            read as differences in prospectivity.
          </p>
        </>
      )}
    </>
  );
}

export function TargetList({ state, onSearch, onSelect, selectedCellId, initialN = 10, initialMinKm = 10 }:
  TargetListProps) {
  const [n, setN] = useState(initialN);
  const [minKm, setMinKm] = useState(initialMinKm);
  const [applied, setApplied] = useState({ n: initialN, minKm: initialMinKm });
  const method = useDialog();
  const ready = state.status === "ready" ? state : null;
  const note = ready ? tieNote(ready.targets) : null;
  const groups = ready ? tieGroups(ready.targets) : [];
  const inExactTie = (rank: number) => groups.some((g) => g.exact && rank >= g.first && rank <= g.last);
  const methodLink = (
    <button type="button" className="link" onClick={method.open}>View ranking method</button>
  );
  return (
    <section aria-labelledby="targets-h" className="pane targets-pane">
      <h2 id="targets-h" className="pane-title">Exploration targets</h2>
      <details className="filters">
        <summary>
          Filters <span className="muted">{applied.n} targets · min. {applied.minKm} km from deposits</span>
        </summary>
        <form
          className="target-form"
          onSubmit={(e) => {
            e.preventDefault();
            setApplied({ n, minKm });
            onSearch(n, minKm);
          }}
        >
          <label htmlFor="tf-n"><span className="sr-only">Number of </span>Targets</label>
          <input id="tf-n" type="number" min={1} max={MAX_N} value={n}
                 onChange={(e) => setN(Number(e.target.value))} />
          <label htmlFor="tf-km">Min. distance <span className="sr-only">from known deposits </span>(km)</label>
          <input id="tf-km" type="number" min={0} max={MAX_KM} value={minKm}
                 onChange={(e) => setMinKm(Number(e.target.value))} />
          <button type="button" className="link" onClick={method.open}>How targets are selected</button>
          <button type="submit" aria-describedby="targets-status">Apply filters</button>
        </form>
      </details>

      <p id="targets-status" className="target-count small" role="status">
        {state.status === "loading" && "Loading targets…"}
        {ready && `${ready.targets.length} ${ready.targets.length === 1 ? "target" : "targets"}`}
        {ready && !note && ready.targets.length > 0 && methodLink}
      </p>
      {note && (
        <div className="tie-note small" role="note">
          <p>{note}</p>
          {methodLink}
        </div>
      )}

      {state.status === "error" && <p role="alert" className="error">{errorMessage(state.error)}</p>}
      {ready && ready.targets.length === 0 && (
        <p>No target matches these filters. Try a smaller distance from known deposits.</p>
      )}
      <div className="target-scroll">
        {state.status === "loading" && (
          <ul aria-busy="true" aria-label="Loading targets" className="targets">
            {[0, 1, 2, 3, 4].map((i) => <li key={i} className="skeleton line" />)}
          </ul>
        )}
        {ready && ready.targets.length > 0 && (
          <>
            <div className="target-head" aria-hidden="true">
              <span>Target</span><span className="r">Score</span><span>Reliability</span>
              <span className="r">Distance</span>
            </div>
            <ol className="targets">
              {ready.targets.map((t) => {
                const reason = targetReason(t);
                const selected = t.cell_id === selectedCellId;
                return (
                  <li key={t.cell_id}>
                    <button
                      type="button"
                      className={selected ? "target selected" : "target"}
                      aria-current={selected ? "true" : undefined}
                      aria-label={`Target ${t.rank}, score ${fmtScore(t.score)}, ${t.confidence} reliability, ` +
                        `${fmtKm(t.dist_any_deposit_km)} from known deposits. Zoom to and explain.`}
                      aria-describedby={`reason-${t.cell_id}`}
                      title={reason}
                      onClick={() => onSelect(t)}
                    >
                      <span className="rank">{t.rank}</span>
                      <span className="num r target-score">{fmtScore(t.score)}</span>
                      <span className="rel"><span className={`dot ${t.confidence}`} />{cap(t.confidence)}</span>
                      <span className="num r target-dist">{fmtKm(t.dist_any_deposit_km)}</span>
                      <span id={`reason-${t.cell_id}`} className="sr-only">{reason}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          </>
        )}
      </div>

      <dialog {...method.props} className="wide-dialog" aria-labelledby="rank-method-h">
        <div className="pane-head">
          <h2 id="rank-method-h">Ranking method</h2>
          <button type="button" className="link" onClick={method.close}>Close</button>
        </div>
        {note && <p>{note}</p>}
        <RankingMethod targets={ready?.targets ?? []} ranking={ready?.ranking}
                       minSeparationKm={ready?.minSeparationKm} tied={inExactTie} />
      </dialog>
    </section>
  );
}
