import type { LayerInfo } from "../api/client";
import type { BaseLayer, OverlayLayer } from "../lib/legend";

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

const COMPONENT_LAYERS: BaseLayer[] = ["component_source", "component_energy", "component_pathway", "component_deposition"];
const MODEL_LAYERS: BaseLayer[] = ["model_A", "model_B", "model_PUBAG"];
const ADVANCED_OVERLAYS: OverlayLayer[] = ["uncertainty", "pubag_disagreement"];

export function LayerControls(p: LayerControlsProps) {
  const have = new Set(p.layers.map((l) => l.name));
  const radio = (b: BaseLayer) =>
    have.has(b) && (
      <label key={b} className="row">
        <input type="radio" name="base-layer" value={b} checked={p.base === b} onChange={() => p.onBase(b)} />
        {LABELS[b]}
      </label>
    );
  const check = (o: OverlayLayer) =>
    have.has(o) && (
      <label key={o} className="row">
        <input type="checkbox" checked={p.overlays[o]} onChange={(e) => p.onOverlay(o, e.target.checked)} />
        {LABELS[o]}
      </label>
    );
  // collapsed groups open by themselves when they hold the active choice, so it is never hidden
  const modelActive = MODEL_LAYERS.includes(p.base);
  const advancedActive = ADVANCED_OVERLAYS.some((o) => p.overlays[o]);
  return (
    <section aria-labelledby="layers-h" className="pane">
      <h2 id="layers-h" className="sr-only">Map layers</h2>
      <fieldset>
        <legend>Prospectivity</legend>
        {radio("score")}
      </fieldset>
      <fieldset>
        <legend>Mineral-system components</legend>
        {COMPONENT_LAYERS.map(radio)}
      </fieldset>
      <details className="layer-group" open={modelActive || undefined}>
        <summary>Model comparison</summary>
        <fieldset>
          <legend className="sr-only">Model comparison</legend>
          {radio("model_A")}
          {radio("model_B")}
          <p className="small group-note">Experimental, not selected for serving:</p>
          {radio("model_PUBAG")}
        </fieldset>
      </details>
      <OpacitySlider label="Main layer opacity" value={p.baseOpacity} onChange={p.onBaseOpacity} />
      <fieldset>
        <legend>Reliability and uncertainty</legend>
        {check("confidence")}
        <details className="layer-group" open={advancedActive || undefined}>
          <summary>Advanced uncertainty</summary>
          {ADVANCED_OVERLAYS.map(check)}
        </details>
        <OpacitySlider label="Overlay opacity" value={p.opacity} onChange={p.onOpacity} />
      </fieldset>
    </section>
  );
}

export { LABELS as LAYER_LABELS };
