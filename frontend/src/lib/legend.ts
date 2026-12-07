import type { LayerInfo } from "../api/client";

export interface LegendStop {
  value: number;
  color: string;
}
export interface ContinuousLegend {
  type: "continuous";
  min: number;
  max: number;
  unit: string;
  palette: string;
  stops: LegendStop[];
}
export interface CategoricalLegend {
  type: "categorical";
  items: { label: string; color: string }[];
}
export type Legend = ContinuousLegend | CategoricalLegend;

/** Validate the untyped `legend` dict from /layers into a typed legend (throws on malformed input). */
export function parseLegend(info: Pick<LayerInfo, "legend" | "name">): Legend {
  const l = info.legend as Record<string, unknown>;
  if (l.type === "continuous" && Array.isArray(l.stops) && l.stops.length >= 2) {
    return {
      type: "continuous",
      min: Number(l.min),
      max: Number(l.max),
      unit: String(l.unit ?? ""),
      palette: String(l.palette ?? ""),
      stops: (l.stops as LegendStop[]).map((s) => ({ value: Number(s.value), color: String(s.color) })),
    };
  }
  if (l.type === "categorical" && Array.isArray(l.items)) {
    return { type: "categorical", items: l.items as CategoricalLegend["items"] };
  }
  throw new Error(`layer ${info.name}: malformed legend`);
}

/** CSS linear-gradient for a continuous legend, stops placed at their value position. */
export function gradientCss(l: ContinuousLegend): string {
  const span = l.max - l.min || 1;
  const parts = l.stops.map((s) => `${s.color} ${(((s.value - l.min) / span) * 100).toFixed(1)}%`);
  return `linear-gradient(to right, ${parts.join(", ")})`;
}

/** Base (mutually exclusive) raster layers in display order; overlays are toggled separately. */
export const BASE_LAYERS = [
  "score",
  "component_source",
  "component_energy",
  "component_pathway",
  "component_deposition",
  "model_A",
  "model_B",
  "model_PUBAG",
] as const;
export const OVERLAY_LAYERS = ["confidence", "uncertainty", "pubag_disagreement"] as const;
export type BaseLayer = (typeof BASE_LAYERS)[number];
export type OverlayLayer = (typeof OVERLAY_LAYERS)[number];
