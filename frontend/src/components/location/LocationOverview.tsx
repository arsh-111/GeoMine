import type { Explanation } from "../../api/client";
import { COMPONENTS, RANKING_NOTE, fmtCoord, fmtPercentile, fmtScore, splitDriver, titleCase } from "../../lib/format";
import { type BaseLayer, type ContinuousLegend, gradientCss } from "../../lib/legend";
import { LAYER_LABELS } from "../LayerControls";
import { ReliabilityBlock } from "./ReliabilityBlock";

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

/** One driver in plain words: the API text without its points prefix and criterion code (both shown verbatim
 * under "Inspect evidence"). Unparsed text is shown unchanged. */
function PlainDriver({ text, points }: { text: string; points: number }) {
  const d = splitDriver(text);
  return (
    <li className={points >= 0 ? "pos" : "neg"}>
      {d ? titleCase(d.text) : text}
      <span className="driver-meta">
        {" "}{points >= 0 ? "raises" : "lowers"} the score{d ? ` · ${d.component}` : ""}
      </span>
    </li>
  );
}

export function LocationOverview({ d, ramp, base }: { d: Explanation; ramp?: ContinuousLegend; base: BaseLayer }) {
  const layerPct = layerPercentile(d, base);
  return (
    <>
      <p className="meta num">{fmtCoord(d.lat, d.lon)}</p>
      <div className="readout">
        <div className="readout-score">
          <span className="score num" aria-label={`Score ${fmtScore(d.score)} out of 100`}>{fmtScore(d.score)}</span>
          <span className="unit">prospectivity score, 0–100</span>
        </div>
        <div className="readout-pct">
          <span className="pct num">{fmtPercentile(d.percentile)}</span>
          <span className="unit">regional percentile</span>
        </div>
      </div>
      <PercentileRuler percentile={d.percentile} ramp={ramp} />
      <p className="ranking-note">{RANKING_NOTE}</p>
      {base !== "score" && (
        <p className="map-model" role="note">
          Map shows {LAYER_LABELS[base]}
          {layerPct !== null && <> (this cell: {fmtPercentile(layerPct)})</>}. The score, reliability and drivers here
          are for the served geological baseline.
        </p>
      )}
      <ReliabilityBlock coverage={d.coverage} />

      <h3>Why this score</h3>
      <ol className="drivers">
        {d.drivers.map((dr) => <PlainDriver key={`${dr.kind}-${dr.name}`} text={dr.text} points={dr.points} />)}
      </ol>

      <h3>Mineral-system evidence <span className="muted">(0–1 per component)</span></h3>
      <ul className="bars">
        {COMPONENTS.map((c) => {
          const v = d.components[c];
          return (
            <li key={c}>
              <span className="bar-label">{titleCase(c)}</span>
              <span className="bar" role="meter" aria-valuemin={0} aria-valuemax={1} aria-valuenow={v}
                    aria-label={`${c} component evidence ${v.toFixed(2)} of 1`}>
                <span className={`fill ${c}`} style={{ width: `${Math.max(v, 0.01) * 100}%` }} />
              </span>
              <span className="num">{v.toFixed(2)}</span>
            </li>
          );
        })}
      </ul>
    </>
  );
}
