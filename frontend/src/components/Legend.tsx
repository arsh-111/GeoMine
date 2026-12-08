import { useState } from "react";
import type { LayerInfo } from "../api/client";
import { RANKING_NOTE } from "../lib/format";
import { type Legend as LegendT, gradientCss, parseLegend } from "../lib/legend";

/** What a layer's colours mean, by layer family. Overlays (coverage, spread, disagreement) never get the
 * prospectivity ranking note: they are not rankings. */
function layerNote(name: string): string | null {
  if (name === "score" || name.startsWith("model_")) return RANKING_NOTE;
  if (name.startsWith("component_")) return "Evidence value 0–1 for one mineral-system component; not a probability.";
  return null;
}

function LegendBlock({ info }: { info: LayerInfo }) {
  let legend: LegendT;
  try {
    legend = parseLegend(info);
  } catch {
    return <p role="alert">Legend unavailable for {info.title}.</p>;
  }
  return (
    <div className="legend-block">
      <h3>{info.title}</h3>
      {legend.type === "continuous" ? (
        <>
          <div className="ramp" style={{ background: gradientCss(legend) }} role="img"
               aria-label={`${legend.palette} colour ramp from ${legend.min} to ${legend.max} ${legend.unit}`} />
          <div className="ramp-ticks num">
            <span>{legend.min}</span>
            <span>{legend.unit}</span>
            <span>{legend.max}</span>
          </div>
        </>
      ) : (
        <ul className="swatches">
          {legend.items.map((it) => (
            <li key={it.label}>
              <span className="swatch" style={{ background: it.color }} aria-hidden="true" />
              {it.label}
            </li>
          ))}
        </ul>
      )}
      <details className="about">
        <summary>About this layer</summary>
        <p className="small">{info.description}</p>
      </details>
    </div>
  );
}

/** Compact legend for what is on the map now: the active main layer, active overlays and the point symbols. */
export function Legend({ base, overlays }: { base: LayerInfo | undefined; overlays: LayerInfo[] }) {
  const [open, setOpen] = useState(true);
  const baseNote = base ? layerNote(base.name) : null;
  return (
    <section aria-labelledby="legend-h" className={open ? "map-legend" : "map-legend collapsed"}>
      <div className="pane-head">
        <h2 id="legend-h">Legend</h2>
        <button type="button" className="link" aria-expanded={open} aria-controls="legend-body legend-keys"
                onClick={() => setOpen((o) => !o)}>
          {open ? "Hide" : "Show"}
        </button>
      </div>
      <div id="legend-body" hidden={!open}>
        {base && <LegendBlock info={base} />}
      </div>
      {/* the main layer's note stays visible when collapsed */}
      {baseNote && <p className="ranking-note small"><strong>{baseNote}</strong></p>}
      {/* coverage / uncertainty keys stay visible even when collapsed (CLAUDE.md §10: never hidden) */}
      {overlays.map((o) => (
        <LegendBlock key={o.name} info={o} />
      ))}
      <div id="legend-keys" hidden={!open}>
        <ul className="swatches keys">
          <li><span className="sym-iocg" aria-hidden="true" />Known IOCG deposit (strict class)</li>
          <li><span className="sym-other" aria-hidden="true" />Other mineral deposit</li>
          <li><span className="target-marker static" aria-hidden="true">1</span>Ranked target</li>
          <li><span className="sym-selected" aria-hidden="true" />Selected location (outline: its 2 km cell)</li>
        </ul>
      </div>
    </section>
  );
}
