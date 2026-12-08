import { act, render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { LayerInfo } from "../api/client";
import layersJson from "../test/fixtures/layers.json";

// MapLibre needs WebGL (absent in jsdom). This stub records the calls MapView makes, so we can check that
// opacity is a paint-only change and which layers it touches.
const calls: { paint: [string, string, unknown][]; sources: Record<string, unknown> } = { paint: [], sources: {} };
vi.mock("maplibre-gl", () => {
  class FakeMap {
    private layers = new Set<string>();
    private handlers: Record<string, ((e?: unknown) => void)[]> = {};
    constructor() {
      queueMicrotask(() => this.handlers.load?.forEach((h) => h()));
    }
    on(ev: string, h: (e?: unknown) => void) { (this.handlers[ev] ??= []).push(h); return this; }
    addControl() { return this; }
    addSource(id: string, s: unknown) { calls.sources[id] = s; }
    getSource(id: string) { return { setData: (d: unknown) => { calls.sources[id] = d; } }; }
    addLayer(l: { id: string }) { this.layers.add(l.id); }
    getLayer(id: string) { return this.layers.has(id) ? {} : undefined; }
    setLayoutProperty() {}
    setPaintProperty(id: string, prop: string, v: unknown) { calls.paint.push([id, prop, v]); }
    moveLayer() {}
    flyTo() {}
    getZoom() { return 6; }
    getCenter() { return { lat: 0, lng: 0 }; }
    remove() {}
  }
  class FakeMarker {
    setLngLat() { return this; }
    addTo() { return this; }
    remove() {}
  }
  return { Map: FakeMap, Marker: FakeMarker, NavigationControl: class {}, ScaleControl: class {}, setWorkerUrl: () => {} };
});

const { MapView } = await import("./MapView");
const layers = layersJson as unknown as LayerInfo[];
const props = {
  layers, baseLayer: "score" as const, overlays: { confidence: true, uncertainty: false, pubag_disagreement: false },
  overlayOpacity: 0.7, baseOpacity: 0.8, deposits: null, targets: [], selected: null, selectedRing: null, flyTo: null,
  onPick: () => {}, onBasemapError: () => {},
};

describe("MapView opacity", () => {
  beforeEach(() => {
    calls.paint = [];
  });

  it("applies the main-layer opacity to base rasters and the overlay opacity to overlays only", async () => {
    const { rerender } = render(<MapView {...props} />);
    await act(async () => {}); // fire the stub's "load"
    const opacityOf = (id: string) => calls.paint.filter(([l, p]) => l === id && p === "raster-opacity").at(-1)?.[2];
    expect(opacityOf("score")).toBe(0.8);
    expect(opacityOf("model_A")).toBe(0.8);
    expect(opacityOf("confidence")).toBe(0.7);
    rerender(<MapView {...props} baseOpacity={0.5} />);
    expect(opacityOf("score")).toBe(0.5);
    expect(opacityOf("confidence")).toBe(0.7);
    // only paint properties change: the image sources keep their original URLs and corner coordinates
    const score = layers.find((l) => l.name === "score")!;
    expect(calls.sources["img-score"]).toEqual({ type: "image", url: "/api/layers/score.png", coordinates: score.coordinates });
  });
});
