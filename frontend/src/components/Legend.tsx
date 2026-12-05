import { useState } from "react";
import type { LayerInfo } from "../api/client";
import { RANKING_NOTE } from "../lib/format";
import { type Legend as LegendT, gradientCss, parseLegend } from "../lib/legend";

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
      <p className="small">{info.description}</p>
    </div>
  );
}

export function Legend({ base, overlays }: { base: LayerInfo | undefined; overlays: LayerInfo[] }) {
  const [open, setOpen] = useState(true);
  return (
    <section aria-labelledby="legend-h" className={open ? "map-legend" : "map-legend collapsed"}>
      <div className="pane-head">
        <h2 id="legend-h">Legend</h2>
        <button type="button" className="link" aria-expanded={open} aria-controls="legend-body legend-deposits"
                onClick={() => setOpen((o) => !o)}>
          {open ? "Hide" : "Show"}
        </button>
      </div>
      <p className="ranking-note">
        <strong>{RANKING_NOTE}</strong>{open && " Scores rank cells within this region by mapped mineral-system evidence."}
      </p>
      <div id="legend-body" hidden={!open}>
        {base && <LegendBlock info={base} />}
      </div>
      {/* coverage / uncertainty keys stay visible even when collapsed (CLAUDE.md §10: never hidden) */}
      {overlays.map((o) => (
        <LegendBlock key={o.name} info={o} />
      ))}
      <div id="legend-deposits" hidden={!open}>
        <div className="legend-block">
          <h3>Deposits (Appendix A)</h3>
          <ul className="swatches">
            <li><span className="sym-iocg" aria-hidden="true" />Known IOCG deposit (strict class)</li>
            <li><span className="sym-other" aria-hidden="true" />Other mineral deposit</li>
            <li><span className="target-marker static" aria-hidden="true">1</span>Ranked target</li>
          </ul>
        </div>
      </div>
    </section>
  );
}
