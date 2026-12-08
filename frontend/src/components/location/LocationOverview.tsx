import type { Explanation } from "../../api/client";
import { COMPONENTS, fmtCoord, fmtKm, fmtPercentile, fmtScore, splitDriver, titleCase } from "../../lib/format";
import type { BaseLayer } from "../../lib/legend";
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

/** A driver as a heading in plain words (the API text without points prefix, criterion code and source layer;
 * the full description is not shortened) plus its component and direction. Unparsed text is shown unchanged. */
function PlainDriver({ text, points }: { text: string; points: number }) {
  const d = splitDriver(text);
  return (
    <li className={points >= 0 ? "pos" : "neg"}>
      <span className="driver-text">{d ? titleCase(d.text) : text}</span>
      <span className="driver-meta">{d ? `${d.component}, ` : ""}{points >= 0 ? "raises" : "lowers"} the score</span>
    </li>
  );
}

export function LocationOverview({ d, base, onAsk }: { d: Explanation; base: BaseLayer; onAsk?: () => void }) {
  const layerPct = layerPercentile(d, base);
  const atMax = fmtScore(d.score) === "100.0";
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
      <p className="ranking-note small">
        {atMax
          ? "Top of the 0–100 scale, which other cells can share. A relative ranking, not certainty of a deposit."
          : "Relative ranking within this region, not a probability."}
      </p>
      {base !== "score" && (
        <p className="map-model" role="note">
          Map shows {LAYER_LABELS[base]}
          {layerPct !== null && <> (this cell: {fmtPercentile(layerPct)})</>}. The values here are for the served
          geological baseline.
        </p>
      )}
      <ReliabilityBlock coverage={d.coverage} />

      <h3>Why this score</h3>
      <ol className="drivers">
        {d.drivers.map((dr) => <PlainDriver key={`${dr.kind}-${dr.name}`} text={dr.text} points={dr.points} />)}
      </ol>

      <h3>Mineral-system evidence <span className="muted">(0–1)</span></h3>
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
      <div className="overview-foot">
        <p className="small num nearest">
          Nearest known deposit {fmtKm(d.coverage.dist_any_deposit_km)}; nearest IOCG{" "}
          {fmtKm(d.coverage.dist_known_iocg_km)}
        </p>
        {onAsk && (
          <button type="button" className="ask-link" onClick={onAsk} aria-label="Ask the analyst about this cell">
            Ask analyst
          </button>
        )}
      </div>
    </>
  );
}
