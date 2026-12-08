import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { LayerInfo, Meta } from "../api/client";
import layersJson from "../test/fixtures/layers.json";
import metaJson from "../test/fixtures/meta.json";
import { LayerControls } from "./LayerControls";
import { Legend } from "./Legend";
import { Onboarding } from "./location/Onboarding";

const layers = layersJson as unknown as LayerInfo[];
const meta = metaJson as unknown as Meta;
const layer = (n: string) => layers.find((l) => l.name === n)!;
const off = { confidence: false, uncertainty: false, pubag_disagreement: false };
const controls = (over: Partial<Parameters<typeof LayerControls>[0]> = {}) => (
  <LayerControls layers={layers} base="score" onBase={vi.fn()} overlays={off} onOverlay={vi.fn()} opacity={0.7}
    onOpacity={vi.fn()} baseOpacity={0.8} onBaseOpacity={vi.fn()} {...over} />
);

describe("grouped layer controls", () => {
  it("shows prospectivity, components and coverage; comparison and advanced uncertainty start collapsed", async () => {
    render(controls());
    expect(screen.getByRole("group", { name: "Prospectivity" })).toBeVisible();
    expect(screen.getByRole("group", { name: "Mineral-system components" })).toBeVisible();
    expect(screen.getByRole("radio", { name: "Source component" })).toBeVisible();
    expect(screen.getByRole("checkbox", { name: "Coverage / confidence" })).toBeVisible();
    expect(screen.getByRole("radio", { name: "Model A (comparison)" })).not.toBeVisible();
    expect(screen.getByRole("checkbox", { name: "Uncertainty (refit spread)" })).not.toBeVisible();
    await userEvent.click(screen.getByText("Model comparison", { selector: "summary" }));
    expect(screen.getByRole("radio", { name: "Model A (comparison)" })).toBeVisible();
    // PU bagging stays labelled experimental, apart from the comparison models
    expect(screen.getByRole("radio", { name: "PU bagging (experimental comparison)" })).toBeVisible();
    expect(screen.getByText(/Experimental, not selected for serving/)).toBeVisible();
  });

  it("opens a collapsed group when it holds the active choice", () => {
    render(controls({ base: "model_B", overlays: { ...off, pubag_disagreement: true } }));
    expect(screen.getByRole("radio", { name: "Model B (comparison)" })).toBeVisible();
    expect(screen.getByRole("radio", { name: "Model B (comparison)" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "PU bagging disagreement (not calibrated)" })).toBeVisible();
  });
});

describe("dynamic legend", () => {
  it("component layers get an evidence note, not the prospectivity ranking note", () => {
    render(<Legend base={layer("component_energy")} overlays={[]} />);
    expect(screen.getByText("Energy component (baseline)")).toBeVisible();
    expect(screen.getByText(/Evidence value 0–1 for one mineral-system component; not a probability/)).toBeVisible();
    expect(screen.queryByText("Relative ranking, not probability.")).toBeNull();
  });

  it("never puts the ranking note on coverage or uncertainty keys", () => {
    render(<Legend base={layer("component_source")} overlays={[layer("confidence"), layer("uncertainty")]} />);
    expect(screen.getByText("Model A refit spread")).toBeVisible();
    expect(screen.getByText("low")).toBeVisible();
    expect(screen.queryByText("Relative ranking, not probability.")).toBeNull();
  });

  it("keys deposits, targets and the selected location; layer descriptions sit behind 'About this layer'", async () => {
    render(<Legend base={layer("score")} overlays={[]} />);
    expect(screen.getByText("Known IOCG deposit (strict class)")).toBeVisible();
    expect(screen.getByText("Ranked target")).toBeVisible();
    expect(screen.getByText(/Selected location/)).toBeVisible();
    const desc = screen.getByText(/Colour = regional percentile/);
    expect(desc).not.toBeVisible();
    await userEvent.click(screen.getByText("About this layer"));
    expect(desc).toBeVisible();
  });
});

describe("onboarding (idle location panel)", () => {
  it("shows the region's reliability mix from /meta", () => {
    render(<Onboarding meta={meta} />);
    expect(screen.getByRole("img", { name: "high 16 percent, medium 48 percent, low 36 percent" })).toBeVisible();
    expect(screen.getByText(/30,105 cells/)).toBeVisible();
    expect(screen.getByText(/not the chance of a deposit/)).toBeVisible();
  });

  it("still guides the user while /meta loads or after it fails", () => {
    const { rerender } = render(<Onboarding meta={undefined} />);
    expect(screen.getByText(/Click a cell on the map/)).toBeVisible();
    expect(screen.queryByText(/unavailable/)).toBeNull();
    rerender(<Onboarding meta={null} />);
    expect(screen.getByText(/Click a cell on the map/)).toBeVisible();
    expect(screen.getByText(/reliability summary is unavailable/)).toBeVisible();
  });
});

describe("meta failure is isolated", () => {
  it("the app still loads targets and explains cells when /meta fails", async () => {
    vi.doMock("./MapView", () => ({
      MapView: (p: { onPick: (lat: number, lon: number) => void }) => (
        <button type="button" onClick={() => p.onPick(-20.7, 140.5)}>stub-map</button>
      ),
    }));
    const { default: App } = await import("../App");
    const fx = await Promise.all(["health", "layers", "targets", "explain_cloncurry"].map(
      (n) => import(`../test/fixtures/${n}.json`).then((m) => m.default)));
    const routes: Record<string, [number, unknown]> = {
      "/api/health": [200, fx[0]], "/api/layers": [200, fx[1]], "/api/targets": [200, fx[2]],
      "/api/explain": [200, fx[3]], "/api/layers/deposits.geojson": [200, { type: "FeatureCollection", features: [] }],
      "/api/meta": [500, { detail: "boom" }],
    };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(input instanceof Request ? input.url : String(input));
      const [status, body] = routes[url.pathname] ?? [404, { detail: "unknown" }];
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    }));
    render(<App />);
    await waitFor(() => expect(screen.getByText(/reliability summary is unavailable/)).toBeVisible());
    expect(await screen.findByRole("button", { name: /^Target 1,/ })).toBeVisible();
    await userEvent.click(screen.getByText("stub-map"));
    expect(await screen.findByLabelText(/Score 44\.4/)).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull(); // no startup error banner
  }, 15_000); // imports the whole App: slower than 5 s when the suite runs in parallel
});
