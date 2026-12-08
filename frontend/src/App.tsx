import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import {
  type DepositCollection,
  type Health,
  type LayerInfo,
  type Meta,
  type Target,
  getDeposits,
  getExplanation,
  getHealth,
  getLayers,
  getMeta,
  getTargets,
} from "./api/client";
import { AskPanel } from "./components/AskPanel";
import { ExplainPanel } from "./components/ExplainPanel";
import { Footer } from "./components/Footer";
import { LayerControls } from "./components/LayerControls";
import { Legend } from "./components/Legend";
import { MapView } from "./components/MapView";
import { ModelPanel } from "./components/ModelPanel";
import { Tabs } from "./components/Tabs";
import { TargetList, type TargetsState } from "./components/TargetList";
import { Onboarding } from "./components/location/Onboarding";
import { RANKING_NOTE, errorMessage } from "./lib/format";
import { cellRing, parseCellId, parseGrid } from "./lib/grid";
import { type BaseLayer, type ContinuousLegend, type OverlayLayer, parseLegend } from "./lib/legend";
import { initialSelection, selectionReducer } from "./state/selection";

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [meta, setMeta] = useState<Meta | null | undefined>(undefined); // undefined: loading; null: failed
  const [layers, setLayers] = useState<LayerInfo[]>([]);
  const [deposits, setDeposits] = useState<DepositCollection | null>(null);
  const [startupError, setStartupError] = useState<unknown>(null);
  const [basemapError, setBasemapError] = useState(false);
  const [base, setBase] = useState<BaseLayer>("score");
  const [overlays, setOverlays] = useState<Record<OverlayLayer, boolean>>({
    confidence: false,
    uncertainty: false,
    pubag_disagreement: false,
  });
  const [opacity, setOpacity] = useState(0.7); // overlays
  const [baseOpacity, setBaseOpacity] = useState(0.8); // main layer: lets basemap labels show through
  const [targets, setTargets] = useState<TargetsState>({ status: "loading" });
  const [selection, dispatch] = useReducer(selectionReducer, initialSelection);
  const [flyTo, setFlyTo] = useState<{ lat: number; lon: number; key: number } | null>(null);
  const requestSeq = useRef(0);
  const [railOpen, setRailOpen] = useState(true);
  const [railTab, setRailTab] = useState<"layers" | "targets">("targets");
  const [inspectorTab, setInspectorTab] = useState<"explain" | "ask" | "model">("explain");
  const [fromCitation, setFromCitation] = useState(false);

  useEffect(() => {
    Promise.all([getHealth(), getLayers(), getDeposits()])
      .then(([h, l, d]) => {
        setHealth(h);
        setLayers(l);
        setDeposits(d);
      })
      .catch(setStartupError);
    // optional: onboarding, the cell outline and the model tab use it; a failure must not block the map
    getMeta().then(setMeta).catch(() => setMeta(null));
  }, []);

  const loadTargets = useCallback((n: number, minKm: number) => {
    getTargets(n, minKm)
      .then((r) =>
        setTargets({ status: "ready", targets: r.targets, ranking: r.ranking, minSeparationKm: r.min_separation_km }),
      )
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

  // A map click / Enter only updates the selection: it does not switch tabs, so a user on "Ask analyst" can
  // pick "this cell" for Q6/Q8-Q10 without losing the panel. Targets and citations switch to "Location".
  const explain = useCallback((lat: number, lon: number) => {
    setFromCitation(false);
    const requestId = ++requestSeq.current;
    dispatch({ type: "request", requestId, lat, lon });
    getExplanation(lat, lon)
      .then((data) => dispatch({ type: "success", requestId, data }))
      .catch((error) => dispatch({ type: "failure", requestId, error }));
  }, []);

  const focus = useCallback(
    (lat: number, lon: number) => {
      setFlyTo({ lat, lon, key: Date.now() });
      setInspectorTab("explain");
      explain(lat, lon);
    },
    [explain],
  );
  const selectTarget = useCallback((t: Target) => focus(t.lat, t.lon), [focus]);
  const showCitation = useCallback(
    (lat: number, lon: number) => {
      focus(lat, lon);
      setFromCitation(true); // after focus(): explain() resets it; ExplainPanel then focuses "Back to answer"
    },
    [focus],
  );

  // crosshair at the clicked point while loading, then at the explained cell's centre
  const selected = selection.status === "ready" ? { lat: selection.data.lat, lon: selection.data.lon }
    : selection.status === "idle" ? null : { lat: selection.lat, lon: selection.lon };
  const selectedCellId = selection.status === "ready" ? selection.data.cell_id : undefined;
  const selectedRing = useMemo(() => {
    const grid = parseGrid(meta?.grid);
    const rc = selectedCellId ? parseCellId(selectedCellId) : null;
    return grid && rc ? cellRing(grid, rc.row, rc.col) : null;
  }, [meta, selectedCellId]);
  const byName = new Map(layers.map((l) => [l.name, l]));
  const activeOverlays = (Object.keys(overlays) as OverlayLayer[])
    .filter((o) => overlays[o])
    .flatMap((o) => (byName.get(o) ? [byName.get(o)!] : []));
  let scoreRamp: ContinuousLegend | undefined;
  try {
    const l = byName.get("score");
    const parsed = l ? parseLegend(l) : undefined;
    scoreRamp = parsed?.type === "continuous" ? parsed : undefined;
  } catch {
    scoreRamp = undefined; // the legend shows its own "unavailable" message
  }

  return (
    <div className={railOpen ? "app" : "app rail-closed"}>
      <header className="header">
        <div className="brand">
          <h1>GeoMine</h1>
          <span className="region">IOCG prospectivity, Tennant Creek &ndash; Mount Isa</span>
        </div>
        <div className="header-tags">
          <span className="tag">Primary score: label-free baseline</span>
          <span className="tag guard">{RANKING_NOTE}</span>
        </div>
      </header>
      {startupError !== null && (
        <div role="alert" className="banner error">{errorMessage(startupError)}</div>
      )}
      {basemapError && (
        <div role="status" className="banner warn">
          Basemap tiles could not be loaded (offline?). Overlays, deposits and explanations still work.
        </div>
      )}
      <aside className="rail" aria-label="Map layers and targets">
        <button type="button" className="rail-toggle" aria-expanded={railOpen} aria-controls="rail-body"
                aria-label={railOpen ? "Collapse side panel" : "Expand side panel"}
                onClick={() => setRailOpen((o) => !o)}>
          {railOpen ? "‹" : "›"}
        </button>
        <div id="rail-body" className="rail-body" hidden={!railOpen}>
          <Tabs
            id="rail"
            label="Side panel"
            active={railTab}
            onChange={setRailTab}
            tabs={[
              {
                key: "targets",
                label: "Targets",
                panel: (
                  <TargetList
                    state={targets}
                    onSearch={searchTargets}
                    onSelect={selectTarget}
                    selectedCellId={selection.status === "ready" ? selection.data.cell_id : undefined}
                  />
                ),
              },
              {
                key: "layers",
                label: "Layers",
                panel: (
                  <LayerControls
                    layers={layers}
                    base={base}
                    onBase={setBase}
                    overlays={overlays}
                    onOverlay={(o, on) => setOverlays((st) => ({ ...st, [o]: on }))}
                    opacity={opacity}
                    onOpacity={setOpacity}
                    baseOpacity={baseOpacity}
                    onBaseOpacity={setBaseOpacity}
                  />
                ),
              },
            ]}
          />
        </div>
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
          baseOpacity={baseOpacity}
          deposits={deposits}
          targets={targets.status === "ready" ? targets.targets : []}
          selected={selected}
          selectedRing={selectedRing}
          flyTo={flyTo}
          onPick={explain}
          onBasemapError={() => setBasemapError(true)}
        />
        {layers.length > 0 && <Legend base={byName.get(base)} overlays={activeOverlays} />}
      </main>
      <aside className="inspector" aria-label="Cell explanation and analyst">
        <Tabs
          id="inspector"
          label="Inspector"
          active={inspectorTab}
          onChange={setInspectorTab}
          tabs={[
            {
              key: "explain",
              label: "Location",
              panel: (
                <ExplainPanel
                  state={selection}
                  ramp={scoreRamp}
                  base={base}
                  onBackToAnswer={fromCitation ? () => setInspectorTab("ask") : undefined}
                  idle={<Onboarding meta={meta} />}
                />
              ),
            },
            {
              key: "ask",
              label: "Ask analyst",
              panel: (
                <AskPanel
                  provider={health?.llm_provider}
                  selected={selection.status === "ready" ? { lat: selection.data.lat, lon: selection.data.lon } : null}
                  onCite={(c) => showCitation(c.lat, c.lon)}
                />
              ),
            },
            { key: "model", label: "Model & validation", panel: <ModelPanel meta={meta} health={health} /> },
          ]}
        />
      </aside>
      <Footer />
    </div>
  );
}
