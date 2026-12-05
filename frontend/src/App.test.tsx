import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import explain from "./test/fixtures/explain_cloncurry.json";
import health from "./test/fixtures/health.json";
import layers from "./test/fixtures/layers.json";
import askTargets from "./test/fixtures/ask_targets.json";
import targets from "./test/fixtures/targets.json";

// MapLibre needs WebGL (not available in jsdom): replace the map with a stub that exposes onPick.
vi.mock("./components/MapView", () => ({
  MapView: (p: { onPick: (lat: number, lon: number) => void }) => (
    <button type="button" onClick={() => p.onPick(-20.7, 140.5)}>stub-map</button>
  ),
}));

function stubApi(overrides: Record<string, [number, unknown]> = {}) {
  const routes: Record<string, [number, unknown]> = {
    "/api/health": [200, health],
    "/api/layers": [200, layers],
    "/api/layers/deposits.geojson": [200, { type: "FeatureCollection", features: [] }],
    "/api/targets": [200, targets],
    "/api/explain": [200, explain],
    "/api/ask": [200, askTargets],
    ...overrides,
  };
  const seen: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(input instanceof Request ? input.url : String(input));
      seen.push(url.pathname);
      const [status, body] = routes[url.pathname] ?? [404, { detail: "unknown" }];
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    }),
  );
  return seen;
}

describe("App", () => {
  it("loads layers, targets and explains a picked cell - only via /api", async () => {
    const seen = stubApi();
    render(<App />);
    expect(await screen.findByText(/Target 1|1/, { selector: ".rank" })).toBeInTheDocument();
    await userEvent.click(screen.getByText("stub-map"));
    expect(await screen.findByLabelText(/Score 44\.4/)).toBeInTheDocument();
    expect(seen.every((p) => p.startsWith("/api/"))).toBe(true);
    expect(screen.getAllByText(/Relative ranking, not probability\./).length).toBeGreaterThan(0);
  });

  it("selecting a target explains it", async () => {
    stubApi();
    render(<App />);
    const first = await screen.findByRole("button", { name: /^Target 1,/ });
    await userEvent.click(first);
    await waitFor(() => expect(screen.getByLabelText(/Score 44\.4/)).toBeInTheDocument());
  });

  it("a cited location from the analyst flies the map and explains that cell", async () => {
    const seen = stubApi();
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: /Q2/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Show target 1 on the map/ }));
    await waitFor(() => expect(screen.getByLabelText(/Score 44\.4/)).toBeInTheDocument());
    expect(seen).toContain("/api/ask");
  });

  it("shows a startup error banner when artefacts are missing", async () => {
    stubApi({ "/api/layers": [503, { detail: "artefacts not available" }] });
    render(<App />);
    expect(await screen.findByText(/run step 1/)).toBeInTheDocument();
  });
});
