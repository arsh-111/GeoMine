import {
  type GeoJSONSource,
  Map as MlMap,
  type MapMouseEvent,
  Marker,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type StyleSpecification,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// MapLibre v6 resolves its (self-contained) worker relative to its own module URL, which bundling
// breaks; emit the worker as a hashed asset and point MapLibre at it. Without this, GeoJSON
// layers (deposits) silently never render in the production build.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

setWorkerUrl(workerUrl);
import type { FeatureCollection } from "geojson";
import { useEffect, useRef, useState } from "react";
import { type DepositCollection, type LayerInfo, type Target, layerImageUrl } from "../api/client";
import { BASE_LAYERS, type BaseLayer, OVERLAY_LAYERS, type OverlayLayer } from "../lib/legend";

/** OSM standard raster tiles (decision 2026-12-05) over a plain background: if tiles fail the map,
 * overlays, deposits and explanations keep working. */
const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    },
  },
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#e9e9e4" } },
    { id: "osm", type: "raster", source: "osm", paint: { "raster-saturation": -0.7, "raster-opacity": 0.85 } },
  ],
};

export interface MapViewProps {
  layers: LayerInfo[];
  baseLayer: BaseLayer;
  overlays: Record<OverlayLayer, boolean>;
  overlayOpacity: number;
  /** Paint opacity of the main (base) raster; rendering only, the image values are unchanged. */
  baseOpacity: number;
  deposits: DepositCollection | null;
  targets: Target[];
  selected: { lat: number; lon: number } | null;
  /** True outline of the selected 2 km cell as a closed [lon, lat] ring, or null when it cannot be computed. */
  selectedRing: [number, number][] | null;
  flyTo: { lat: number; lon: number; key: number } | null;
  onPick: (lat: number, lon: number) => void;
  onBasemapError: () => void;
}

const srcId = (name: string) => `img-${name}`;
const EMPTY: FeatureCollection = { type: "FeatureCollection", features: [] };

export function MapView(props: MapViewProps) {
  const { layers, baseLayer, overlays, overlayOpacity, baseOpacity, deposits, targets, selected, selectedRing, flyTo } =
    props;
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const [ready, setReady] = useState(false);
  const onPick = useRef(props.onPick);
  const onBasemapError = useRef(props.onBasemapError);
  useEffect(() => {
    onPick.current = props.onPick;
    onBasemapError.current = props.onBasemapError;
  });

  // --- create the map once the layer list is known -------------------------------------------------
  useEffect(() => {
    if (!container.current || layers.length === 0) return;
    const score = layers.find((l) => l.name === "score") ?? layers[0]!;
    const [w, s, e, n] = score.bounds as [number, number, number, number];
    const m = new MlMap({
      container: container.current,
      style: STYLE,
      bounds: [w, s, e, n],
      fitBoundsOptions: { padding: 20 },
      maxZoom: 13,
      keyboard: true,
      hash: true, // #zoom/lat/lon in the URL: shareable views (and reproducible sharpness checks)
    });
    m.addControl(new NavigationControl({ showCompass: false }), "top-right");
    m.addControl(new ScaleControl({ unit: "metric" }), "bottom-left");
    let reported = false;
    m.on("error", (ev) => {
      // tile load failures carry the failing sourceId (not part of the public ErrorEvent type)
      const sourceId = (ev as unknown as { sourceId?: string }).sourceId;
      if (sourceId === "osm" && !reported) {
        reported = true;
        onBasemapError.current();
      }
    });
    m.on("load", () => {
      for (const l of layers) {
        m.addSource(srcId(l.name), {
          type: "image",
          url: layerImageUrl(l.name),
          coordinates: l.coordinates as [[number, number], [number, number], [number, number], [number, number]],
        });
        m.addLayer({
          id: l.name,
          type: "raster",
          source: srcId(l.name),
          layout: { visibility: "none" },
          // nearest: each 2 km cell stays a crisp block when zoomed (no blending of ranks)
          paint: { "raster-resampling": "nearest", "raster-fade-duration": 0, "raster-opacity": 1 },
        });
      }
      m.addSource("deposits", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({
        id: "deposits-other",
        type: "circle",
        source: "deposits",
        filter: ["!", ["get", "strict_iocg"]],
        paint: { "circle-radius": 3, "circle-color": "#ffffff", "circle-stroke-color": "#333", "circle-stroke-width": 1 },
      });
      m.addLayer({
        id: "deposits-iocg",
        type: "circle",
        source: "deposits",
        filter: ["get", "strict_iocg"],
        paint: {
          "circle-radius": 6,
          "circle-color": "rgba(0,0,0,0)",
          "circle-stroke-color": "#CC79A7",
          "circle-stroke-width": 3,
        },
      });
      m.addSource("selected-cell", { type: "geojson", data: EMPTY });
      // white halo under an accent line: readable on both ends of the viridis ramp
      m.addLayer({ id: "selected-cell-halo", type: "line", source: "selected-cell",
        paint: { "line-color": "#ffffff", "line-width": 4 } });
      m.addLayer({ id: "selected-cell", type: "line", source: "selected-cell",
        paint: { "line-color": "#d81b60", "line-width": 2 } });
      setReady(true);
    });
    m.on("click", (ev: MapMouseEvent) => onPick.current(ev.lngLat.lat, ev.lngLat.lng));
    const keyHandler = (ev: KeyboardEvent) => {
      if (ev.key === "Enter") {
        const c = m.getCenter();
        onPick.current(c.lat, c.lng); // keyboard users explain the cell at the map centre
      }
    };
    container.current.addEventListener("keydown", keyHandler);
    const el = container.current;
    map.current = m;
    return () => {
      el.removeEventListener("keydown", keyHandler);
      m.remove();
      map.current = null;
      setReady(false);
    };
  }, [layers]);

  // --- raster visibility ------------------------------------------------------------------------------
  useEffect(() => {
    const m = map.current;
    if (!ready || !m) return;
    for (const name of BASE_LAYERS) {
      if (!m.getLayer(name)) continue;
      m.setLayoutProperty(name, "visibility", name === baseLayer ? "visible" : "none");
      m.setPaintProperty(name, "raster-opacity", baseOpacity);
    }
    for (const name of OVERLAY_LAYERS) {
      if (!m.getLayer(name)) continue;
      m.setLayoutProperty(name, "visibility", overlays[name] ? "visible" : "none");
      m.setPaintProperty(name, "raster-opacity", overlayOpacity);
      m.moveLayer(name, "deposits-other");
    }
  }, [ready, baseLayer, overlays, overlayOpacity, baseOpacity]);

  useEffect(() => {
    const m = map.current;
    if (!ready || !m || !deposits) return;
    (m.getSource("deposits") as GeoJSONSource).setData(deposits);
  }, [ready, deposits]);

  // --- numbered target markers (DOM buttons: focusable, labelled) ---------------------------------------
  useEffect(() => {
    const m = map.current;
    if (!ready || !m) return;
    const markers = targets.map((t) => {
      const el = document.createElement("button");
      el.className = "target-marker";
      el.textContent = String(t.rank);
      el.setAttribute("aria-label", `Target ${t.rank}: score ${t.score.toFixed(1)}. Explain this cell.`);
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        onPick.current(t.lat, t.lon);
      });
      return new Marker({ element: el }).setLngLat([t.lon, t.lat]).addTo(m);
    });
    return () => markers.forEach((mk) => mk.remove());
  }, [ready, targets]);

  useEffect(() => {
    const m = map.current;
    if (!ready || !m || !selected) return;
    const el = document.createElement("div");
    el.className = "selected-marker"; // crosshair: readable at every zoom, unlike the cell outline
    el.setAttribute("aria-hidden", "true");
    const mk = new Marker({ element: el }).setLngLat([selected.lon, selected.lat]).addTo(m);
    return () => {
      mk.remove();
    };
  }, [ready, selected]);

  useEffect(() => {
    const src = map.current?.getSource("selected-cell") as GeoJSONSource | undefined;
    if (!ready || !src) return;
    src.setData(selectedRing
      ? { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [selectedRing] } }
      : EMPTY);
  }, [ready, selectedRing]);

  useEffect(() => {
    const m = map.current;
    if (!m || !flyTo) return;
    m.flyTo({ center: [flyTo.lon, flyTo.lat], zoom: Math.max(m.getZoom(), 9), essential: true });
  }, [flyTo]);

  return (
    <div
      ref={container}
      className="map"
      role="application"
      aria-label="Prospectivity map. Click a cell, or press Enter for the cell at the map centre, to explain it. Arrow keys pan, plus and minus zoom."
    />
  );
}
