import type { LayerInfo } from "../api/client";
import { BASE_LAYERS, type BaseLayer, OVERLAY_LAYERS, type OverlayLayer } from "../lib/legend";

const LABELS: Record<BaseLayer | OverlayLayer, string> = {
  score: "Prospectivity score (primary)",
  component_source: "Source component",
  component_energy: "Energy component",
  component_pathway: "Pathway component",
  component_deposition: "Deposition component",
  model_A: "Model A (comparison)",
  model_B: "Model B (comparison)",
  model_PUBAG: "PU bagging (experimental comparison)",
  confidence: "Coverage / confidence",
  uncertainty: "Uncertainty (refit spread)",
  pubag_disagreement: "PU bagging disagreement (not calibrated)",
};

export interface LayerControlsProps {
  layers: LayerInfo[];
  base: BaseLayer;
  onBase: (b: BaseLayer) => void;
  overlays: Record<OverlayLayer, boolean>;
  onOverlay: (o: OverlayLayer, on: boolean) => void;
  opacity: number;
  onOpacity: (v: number) => void;
  baseOpacity: number;
  onBaseOpacity: (v: number) => void;
}

function OpacitySlider({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <label className="row opacity">
      <span>{label}</span>
      <input type="range" min={0.2} max={1} step={0.05} value={value} aria-label={label}
             onChange={(e) => onChange(Number(e.target.value))} />
      <span className="num small">{Math.round(value * 100)}%</span>
    </label>
  );
}

export function LayerControls(p: LayerControlsProps) {
  const have = new Set(p.layers.map((l) => l.name));
  return (
    <section aria-labelledby="layers-h" className="pane">
      <h2 id="layers-h" className="sr-only">Map layers</h2>
      <fieldset>
        <legend>Main layer</legend>
        {BASE_LAYERS.filter((b) => have.has(b)).map((b) => (
          <label key={b} className="row">
            <input type="radio" name="base-layer" value={b} checked={p.base === b} onChange={() => p.onBase(b)} />
            {LABELS[b]}
          </label>
        ))}
        <OpacitySlider label="Main layer opacity" value={p.baseOpacity} onChange={p.onBaseOpacity} />
      </fieldset>
      <fieldset>
        <legend>Overlays</legend>
        {OVERLAY_LAYERS.filter((o) => have.has(o)).map((o) => (
          <label key={o} className="row">
            <input type="checkbox" checked={p.overlays[o]} onChange={(e) => p.onOverlay(o, e.target.checked)} />
            {LABELS[o]}
          </label>
        ))}
        <OpacitySlider label="Overlay opacity" value={p.opacity} onChange={p.onOpacity} />
      </fieldset>
    </section>
  );
}

export { LABELS as LAYER_LABELS };
