import { useEffect, useRef } from "react";
import type { Explanation } from "../api/client";
import { COMPONENTS, RANKING_NOTE, errorMessage, fmtCoord, fmtPercentile, fmtPoints, fmtScore, titleCase }
  from "../lib/format";
import { type ContinuousLegend, gradientCss } from "../lib/legend";
import type { SelectionState } from "../state/selection";
import { LAYER_LABELS } from "./LayerControls";
import type { BaseLayer } from "../lib/legend";

/** Regional percentile of the selected map layer for this cell (null for component layers). */
function layerPercentile(d: Explanation, base: BaseLayer): number | null {
  if (base === "score") return d.percentile;
  if (base === "model_A") return d.ml.model_A.percentile;
  if (base === "model_B") return d.ml.model_B.percentile;
  if (base === "model_PUBAG") return d.ml.model_PUBAG?.percentile ?? null;
  return null;
}

const RULER_MARKS = [50, 80, 90]; // p95/p99 would crowd the right end; the tick marks the cell itself

/** Regional-percentile ruler painted with the map's own colour ramp, with a tick at this cell. */
function PercentileRuler({ percentile, ramp }: { percentile: number; ramp?: ContinuousLegend }) {
  const at = Math.min(Math.max(percentile, 0), 100);
  return (
    <div className="ruler" role="img"
         aria-label={`Regional percentile ${fmtPercentile(percentile)} on a 0 to 100 scale`}>
      <div className="ruler-track" style={ramp ? { background: gradientCss(ramp) } : undefined}>
        {/* clamp keeps the 3 px tick inside the track at p0 / p100 */}
        <span className="ruler-tick" style={{ left: `clamp(1.5px, ${at}%, calc(100% - 1.5px))` }} />
      </div>
      <div className="ruler-marks" aria-hidden="true">
        {RULER_MARKS.map((m) => (
          <span key={m} style={{ left: `${m}%` }}>p{m}</span>
        ))}
      </div>
    </div>
  );
}

function Body({ d, ramp, base }: { d: Explanation; ramp?: ContinuousLegend; base: BaseLayer }) {
  const ga = d.reference.ga_potential;
  const pu = d.ml.model_PUBAG;
  const layerPct = layerPercentile(d, base);
  return (
    <>
      <p className="meta num">
        <code>{d.cell_id}</code> <span>{fmtCoord(d.lat, d.lon)}</span>
      </p>
      <div className="readout">
        <div className="readout-score">
          <span className="score num" aria-label={`Score ${fmtScore(d.score)} out of 100`}>{fmtScore(d.score)}</span>
          <span className="unit">score, 0–100</span>
        </div>
        <div className="readout-pct">
          <span className="pct num">{fmtPercentile(d.percentile)}</span>
          <span className="unit">regional percentile</span>
        </div>
        <span className={`badge ${d.coverage.confidence}`} aria-label={`Confidence ${d.coverage.confidence}`}>
          {d.coverage.confidence} confidence
        </span>
      </div>
      <PercentileRuler percentile={d.percentile} ramp={ramp} />
      <p className="ranking-note">{RANKING_NOTE}</p>
      {base !== "score" && (
        <p className="small map-model">
          Map shows {LAYER_LABELS[base]}
          {layerPct !== null && <> (this cell: {fmtPercentile(layerPct)})</>}; the score above and the drivers
          below are the served baseline.
        </p>
      )}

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
              <span className="num">{v.toFixed(2)}</span>
              <span className="num muted">{fmtPoints(-d.decomposition.deductions[c])}</span>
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
      <dl className="kv num">
        <dt>GA comprehensive</dt>
        <dd>{ga.comprehensive.final.toFixed(3)}</dd>
        <dt>GA consistently-mapped</dt>
        <dd>{ga.consistently_mapped.final.toFixed(3)}</dd>
      </dl>
      <p className="small">{d.reference.note}</p>

      <details>
        <summary>Data-driven comparison (Model A / B / PU bagging)</summary>
        <dl className="kv num">
          <dt>Model A</dt>
          <dd>{fmtPercentile(d.ml.model_A.percentile)}</dd>
          <dt>Model B</dt>
          <dd>{fmtPercentile(d.ml.model_B.percentile)}</dd>
          <dt>Model A refit spread</dt>
          <dd>&plusmn;{d.ml.uncertainty.refit_pct_std.toFixed(1)} percentile pts</dd>
          {pu && (
            <>
              <dt>PU bagging (experimental)</dt>
              <dd>{fmtPercentile(pu.percentile)}</dd>
              {pu.ensemble_disagreement && (
                <>
                  <dt>PU member disagreement</dt>
                  <dd>&plusmn;{pu.ensemble_disagreement.member_percentile_std.toFixed(1)} percentile pts</dd>
                </>
              )}
            </>
          )}
        </dl>
        {pu?.top_drivers && (
          <>
            <p className="small">PU bagging drivers (contributions vs a reference cell, not causes):</p>
            <ol className="pu-drivers small">
              {pu.top_drivers.map((t) => <li key={t}>{t}</li>)}
            </ol>
            {pu.ensemble_disagreement && <p className="small">{pu.ensemble_disagreement.note}</p>}
          </>
        )}
        <p className="small">{d.ml.note}</p>
      </details>
      <p className="small">Model version <code>{d.model_version}</code></p>
    </>
  );
}

export interface ExplainPanelProps {
  state: SelectionState;
  /** Colour ramp of the score layer (from /layers), used for the percentile ruler. */
  ramp?: ContinuousLegend;
  /** Main map layer, so the panel can say which model the map shows. */
  base?: BaseLayer;
  /** Shown when the user arrived here from an analyst citation. */
  onBackToAnswer?: () => void;
}

export function ExplainPanel({ state, ramp, base = "score", onBackToAnswer }: ExplainPanelProps) {
  // Following a citation hides the Ask panel that held keyboard focus: move focus to "Back to answer".
  const back = useRef<HTMLButtonElement>(null);
  const hasBack = onBackToAnswer !== undefined;
  useEffect(() => {
    if (hasBack) back.current?.focus();
  }, [hasBack]);
  return (
    <section aria-labelledby="explain-h" className="pane explain" aria-live="polite">
      <div className="pane-head">
        <h2 id="explain-h">Why this score?</h2>
        {onBackToAnswer && (
          <button ref={back} type="button" className="link" onClick={onBackToAnswer}>Back to answer</button>
        )}
      </div>
      {state.status === "idle" && (
        <p className="empty">Click a cell on the map or pick a target to see its score and what drives it. Keyboard:
          focus the map and press Enter.</p>
      )}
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
      {state.status === "ready" && <Body d={state.data} ramp={ramp} base={base} />}
    </section>
  );
}
