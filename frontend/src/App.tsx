import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import {
  type DepositCollection,
  type Health,
  type LayerInfo,
  type Target,
  getDeposits,
  getExplanation,
  getHealth,
  getLayers,
  getTargets,
} from "./api/client";
import { AskPanel } from "./components/AskPanel";
import { ExplainPanel } from "./components/ExplainPanel";
import { Footer } from "./components/Footer";
import { LayerControls } from "./components/LayerControls";
import { Legend } from "./components/Legend";
import { MapView } from "./components/MapView";
import { TargetList, type TargetsState } from "./components/TargetList";
import { RANKING_NOTE, errorMessage } from "./lib/format";
import type { BaseLayer, OverlayLayer } from "./lib/legend";
import { initialSelection, selectionReducer } from "./state/selection";

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [layers, setLayers] = useState<LayerInfo[]>([]);
  const [deposits, setDeposits] = useState<DepositCollection | null>(null);
  const [startupError, setStartupError] = useState<unknown>(null);
  const [basemapError, setBasemapError] = useState(false);
  const [base, setBase] = useState<BaseLayer>("score");
  const [overlays, setOverlays] = useState<Record<OverlayLayer, boolean>>({ confidence: false, uncertainty: false });
  const [opacity, setOpacity] = useState(0.7);
  const [targets, setTargets] = useState<TargetsState>({ status: "loading" });
  const [selection, dispatch] = useReducer(selectionReducer, initialSelection);
  const [flyTo, setFlyTo] = useState<{ lat: number; lon: number; key: number } | null>(null);
  const requestSeq = useRef(0);

  useEffect(() => {
    Promise.all([getHealth(), getLayers(), getDeposits()])
      .then(([h, l, d]) => {
        setHealth(h);
        setLayers(l);
        setDeposits(d);
      })
      .catch(setStartupError);
  }, []);

  const loadTargets = useCallback((n: number, minKm: number) => {
    getTargets(n, minKm)
      .then((r) => setTargets({ status: "ready", targets: r.targets }))
      .catch((error) => setTargets({ status: "error", error }));
  }, []);
  const searchTargets = useCallback(
    (n: number, minKm: number) => {
      setTargets({ status: "loading" });
      loadTargets(n, minKm);
    },
    [loadTargets],
  );
  useEffect(() => loadTargets(10, 10), [loadTargets]); // initial state is already "loading"

  const explain = useCallback((lat: number, lon: number) => {
    const requestId = ++requestSeq.current;
    dispatch({ type: "request", requestId, lat, lon });
    getExplanation(lat, lon)
      .then((data) => dispatch({ type: "success", requestId, data }))
      .catch((error) => dispatch({ type: "failure", requestId, error }));
  }, []);

  const focus = useCallback(
    (lat: number, lon: number) => {
      setFlyTo({ lat, lon, key: Date.now() });
      explain(lat, lon);
    },
    [explain],
  );
  const selectTarget = useCallback((t: Target) => focus(t.lat, t.lon), [focus]);

  const selected = selection.status === "idle" ? null : { lat: selection.lat, lon: selection.lon };
  const byName = new Map(layers.map((l) => [l.name, l]));
  const activeOverlays = (Object.keys(overlays) as OverlayLayer[])
    .filter((o) => overlays[o])
    .flatMap((o) => (byName.get(o) ? [byName.get(o)!] : []));

  return (
    <div className="app">
      <header className="header">
        <h1>GeoMine &middot; IOCG prospectivity, Tennant Creek &ndash; Mount Isa</h1>
        <span className="small">{RANKING_NOTE} Primary score: label-free baseline.</span>
      </header>
      {startupError !== null && (
        <div role="alert" className="banner error">{errorMessage(startupError)}</div>
      )}
      {basemapError && (
        <div role="status" className="banner warn">
          Basemap tiles could not be loaded (offline?). Overlays, deposits and explanations still work.
        </div>
      )}
      <aside className="sidebar">
        <LayerControls
          layers={layers}
          base={base}
          onBase={setBase}
          overlays={overlays}
          onOverlay={(o, on) => setOverlays((s) => ({ ...s, [o]: on }))}
          opacity={opacity}
          onOpacity={setOpacity}
        />
        <Legend base={byName.get(base)} overlays={activeOverlays} />
        <TargetList
          state={targets}
          onSearch={searchTargets}
          onSelect={selectTarget}
          selectedCellId={selection.status === "ready" ? selection.data.cell_id : undefined}
        />
      </aside>
      <main className="main">
        {layers.length === 0 && startupError === null && (
          <div className="map-loading" aria-busy="true">Loading map layers&hellip;</div>
        )}
        <MapView
          layers={layers}
          baseLayer={base}
          overlays={overlays}
          overlayOpacity={opacity}
          deposits={deposits}
          targets={targets.status === "ready" ? targets.targets : []}
          selected={selected}
          flyTo={flyTo}
          onPick={explain}
          onBasemapError={() => setBasemapError(true)}
        />
      </main>
      <aside className="panel">
        <ExplainPanel state={selection} />
        <AskPanel
          provider={health?.llm_provider}
          selected={selection.status === "ready" ? { lat: selection.data.lat, lon: selection.data.lon } : null}
          onCite={(c) => focus(c.lat, c.lon)}
        />
      </aside>
      <Footer />
    </div>
  );
}
