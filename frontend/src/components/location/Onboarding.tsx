import type { Meta } from "../../api/client";
import { RANKING_NOTE } from "../../lib/format";

const LEVELS = ["high", "medium", "low"] as const;

/** Idle state of the location inspector: how to start, plus the region's reliability mix from /meta.
 * `meta` undefined = still loading, null = failed (the rest of the app is unaffected). */
export function Onboarding({ meta }: { meta: Meta | null | undefined }) {
  const counts = meta?.confidence_counts;
  const total = counts ? LEVELS.reduce((s, k) => s + (counts[k] ?? 0), 0) : 0;
  return (
    <div className="onboarding">
      <p>
        The map ranks 2 km cells by mapped IOCG mineral-system evidence. <strong>{RANKING_NOTE}</strong>
      </p>
      <ul className="steps">
        <li>Click a cell on the map to see its score, reliability and what drives it. Keyboard: focus the map and
          press Enter.</li>
        <li>Or pick a ranked target from the list on the left.</li>
        <li>Or ask the analyst a question in plain words.</li>
      </ul>
      {counts && total > 0 && (
        <div className="conf-mix">
          <h3>Reliability across the region</h3>
          <div className="conf-bar" role="img" aria-label={LEVELS.map((k) =>
            `${k} ${((100 * (counts[k] ?? 0)) / total).toFixed(0)} percent`).join(", ")}>
            {LEVELS.map((k) => (
              <span key={k} className={`seg ${k}`} style={{ width: `${(100 * (counts[k] ?? 0)) / total}%` }} />
            ))}
          </div>
          <ul className="conf-legend small num">
            {LEVELS.map((k) => (
              <li key={k}>
                <span className={`badge ${k}`}>{k}</span> {((100 * (counts[k] ?? 0)) / total).toFixed(0)}%
                {" "}({(counts[k] ?? 0).toLocaleString("en-AU")} cells)
              </li>
            ))}
          </ul>
          <p className="small">Reliability reflects data coverage and model agreement, not the chance of a deposit.</p>
        </div>
      )}
      {meta === null && <p className="small">The regional reliability summary is unavailable right now.</p>}
    </div>
  );
}
