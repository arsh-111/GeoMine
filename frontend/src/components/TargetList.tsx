import { useState } from "react";
import type { Target } from "../api/client";
import { errorMessage, fmtCoord, fmtPercentile, fmtScore } from "../lib/format";

export type TargetsState =
  | { status: "loading" }
  | { status: "ready"; targets: Target[] }
  | { status: "error"; error: unknown };

export interface TargetListProps {
  state: TargetsState;
  onSearch: (n: number, minKm: number) => void;
  onSelect: (t: Target) => void;
  selectedCellId?: string;
  initialN?: number;
  initialMinKm?: number;
}

export function TargetList({ state, onSearch, onSelect, selectedCellId, initialN = 10, initialMinKm = 10 }:
  TargetListProps) {
  const [n, setN] = useState(initialN);
  const [minKm, setMinKm] = useState(initialMinKm);
  return (
    <section aria-labelledby="targets-h" className="pane">
      <h2 id="targets-h" className="sr-only">Top targets</h2>
      <form
        className="target-form"
        onSubmit={(e) => {
          e.preventDefault();
          onSearch(n, minKm);
        }}
      >
        <label>
          Count
          <input type="number" min={1} max={50} value={n} onChange={(e) => setN(Number(e.target.value))} />
        </label>
        <label>
          Min. km from known
          <input type="number" min={0} max={500} value={minKm} onChange={(e) => setMinKm(Number(e.target.value))} />
        </label>
        <button type="submit">Update</button>
      </form>
      <p className="small">
        Ranked by baseline score, at least 20 km apart, offshore cells excluded. The distance filter is applied
        after scoring.
      </p>
      {state.status === "loading" && (
        <ul aria-busy="true" aria-label="Loading targets">
          {[0, 1, 2].map((i) => <li key={i} className="skeleton line" />)}
        </ul>
      )}
      {state.status === "error" && <p role="alert" className="error">{errorMessage(state.error)}</p>}
      {state.status === "ready" && state.targets.length === 0 && <p>No target matches these filters.</p>}
      {state.status === "ready" && state.targets.length > 0 && (
        <ol className="targets">
          {state.targets.map((t) => (
            <li key={t.cell_id}>
              <button
                type="button"
                className={t.cell_id === selectedCellId ? "target selected" : "target"}
                aria-current={t.cell_id === selectedCellId ? "true" : undefined}
                aria-label={`Target ${t.rank}, score ${fmtScore(t.score)}, ${t.confidence} confidence. Zoom to and explain.`}
                onClick={() => onSelect(t)}
              >
                <span className="rank">{t.rank}</span>
                <span className="target-body">
                  <span className="target-line">
                    <strong className="num">{fmtScore(t.score)}</strong>
                    <span className="num muted">{fmtPercentile(t.percentile)}</span>
                    <span className={`badge ${t.confidence}`}>{t.confidence}</span>
                  </span>
                  <span className="target-line small num">
                    {fmtCoord(t.lat, t.lon)}, {t.dist_any_deposit_km.toFixed(0)} km from known
                  </span>
                  <span className="target-reason small">{t.reason}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
