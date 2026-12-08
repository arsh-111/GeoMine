import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError, type Explanation, type LayerInfo, type Target } from "../api/client";
import explain from "../test/fixtures/explain_cloncurry.json";
import layersJson from "../test/fixtures/layers.json";
import targetsJson from "../test/fixtures/targets.json";
import { ExplainPanel } from "./ExplainPanel";
import { Footer } from "./Footer";
import { LayerControls } from "./LayerControls";
import { Legend } from "./Legend";
import { TargetList } from "./TargetList";

const data = explain as unknown as Explanation;
const layers = layersJson as unknown as LayerInfo[];
const targets = targetsJson.targets as unknown as Target[];

describe("ExplainPanel (Location inspector)", () => {
  const ready = (d: Explanation, extra: Record<string, unknown> = {}) =>
    render(<ExplainPanel state={{ status: "ready", requestId: 1, lat: -20.7, lon: 140.5, data: d }} {...extra} />);
  const section = (title: string) => screen.getByText(title, { selector: "summary" }).parentElement as HTMLDetailsElement;

  it("default overview: coordinates, score, percentile, reliability, 3 plain drivers, 4 bars, distances", () => {
    ready(data);
    const readout = document.querySelector(".readout") as HTMLElement;
    expect(within(readout).getByLabelText(/Score 44\.4 out of 100/)).toBeVisible();
    expect(within(readout).getByText("p91")).toBeVisible();
    expect(screen.getByText(/20\.\d+°S, 140\.\d+°E/)).toBeVisible();
    expect(screen.getByLabelText(`Confidence ${data.coverage.confidence}`)).toBeVisible();
    expect(screen.getAllByRole("meter")).toHaveLength(4);
    const drivers = document.querySelectorAll(".drivers li");
    expect(drivers).toHaveLength(3);
    // plain heading + component and direction; the full description is kept, not shortened
    expect(drivers[0]?.textContent).toBe("Limited deposition evidence (component 0.12 of 1)deposition, lowers the score");
    expect(screen.getByText(/Nearest known deposit .*; nearest IOCG/)).toBeVisible();
    expect(screen.getByText("Relative ranking within this region, not a probability.")).toBeVisible();
    // the three secondary sections start collapsed
    for (const t of ["Inspect geological evidence", "Compare predictions", "Advanced technical details"]) {
      expect(section(t).open).toBe(false);
    }
    // technical values are not visible by default
    expect(screen.getByText(data.cell_id)).not.toBeVisible();
    expect(screen.getByText(data.model_version)).not.toBeVisible();
    expect(screen.getByText("GA comprehensive")).not.toBeVisible();
  });

  it("a maximum score is never presented as certainty", () => {
    ready({ ...data, score: 100, percentile: 100 });
    expect(screen.getByText(/Top of the 0–100 scale, which other cells can share\. A relative ranking, not certainty of a deposit\./))
      .toBeVisible();
  });

  it("offers the analyst for this cell", async () => {
    const onAsk = vi.fn();
    ready(data, { onAsk });
    await userEvent.click(screen.getByRole("button", { name: "Ask the analyst about this cell" }));
    expect(onAsk).toHaveBeenCalled();
  });

  it("status for screen readers stays in a live region, not as visible text", () => {
    ready(data);
    const live = document.querySelector('[aria-live="polite"]')!;
    expect(live).toHaveClass("sr-only");
    expect(live).toHaveTextContent(/Explanation loaded: score 44\.4/);
  });

  it("has loading and error states", () => {
    const { rerender } = render(<ExplainPanel state={{ status: "loading", requestId: 1, lat: 0, lon: 0 }} />);
    expect(screen.getByLabelText("Loading explanation")).toHaveAttribute("aria-busy", "true");
    rerender(
      <ExplainPanel state={{ status: "error", requestId: 1, lat: 0, lon: 0, error: new ApiError(404, "x") }} />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/outside the 2 km grid/);
  });

  const withCoverage = (c: Partial<Explanation["coverage"]>): Explanation => ({ ...data, coverage: { ...data.coverage, ...c } });

  it("reliability warnings are visible without expanding, at any confidence; 'no flags' only when the API has none", () => {
    const { rerender } = render(<ExplainPanel state={{ status: "ready", requestId: 1, lat: 0, lon: 0,
      data: withCoverage({ confidence: "low", missing_layers: ["D3"], reasons: ["missing layer(s) D3 (no AusREM data in this cell)"], flags: ["missing"] }) }} />);
    expect(screen.getByText(/no AusREM data/)).toBeVisible();
    expect(screen.queryByText(/No reliability flags/)).toBeNull();
    expect(screen.getByText(/coverage and model agreement, not a probability/)).toBeVisible();
    // a high-confidence cell can still carry warnings: they are shown, not assumed away
    rerender(<ExplainPanel state={{ status: "ready", requestId: 2, lat: 0, lon: 0,
      data: withCoverage({ confidence: "high", reasons: ["thin layer(s) S6"], flags: ["thin"] }) }} />);
    expect(screen.getByText("thin layer(s) S6")).toBeVisible();
    expect(screen.queryByText(/No reliability flags/)).toBeNull();
    rerender(<ExplainPanel state={{ status: "ready", requestId: 3, lat: 0, lon: 0,
      data: withCoverage({ confidence: "high", reasons: [], flags: ["offshore"] }) }} />);
    expect(screen.getByText("Flags: offshore")).toBeVisible();
    rerender(<ExplainPanel state={{ status: "ready", requestId: 4, lat: 0, lon: 0,
      data: withCoverage({ confidence: "high", reasons: [], flags: [] }) }} />);
    expect(screen.getByText("No reliability flags for this cell.")).toBeVisible();
  });

  it("'Inspect geological evidence': 0–1 evidence and points lost in separate columns, original drivers, coverage", async () => {
    ready(withCoverage({ missing_layers: ["D3"], thin_layers: ["S6", "P4"] }));
    const dep = screen.getByRole("meter", { name: /deposition component evidence/ });
    expect(dep.parentElement).toHaveTextContent(data.components.deposition.toFixed(2));
    expect(dep.parentElement).not.toHaveTextContent(/pts/);
    const table = screen.getByRole("table", { name: /Evidence is the component value/ });
    expect(table).not.toBeVisible();
    await userEvent.click(screen.getByText("Inspect geological evidence"));
    expect(table).toBeVisible();
    expect(within(table).getByRole("columnheader", { name: "Evidence (0–1)" })).toBeVisible();
    expect(within(table).getByRole("columnheader", { name: "Points lost" })).toBeVisible();
    const row = within(table).getByRole("row", { name: /Deposition/ });
    expect(row).toHaveTextContent(data.components.deposition.toFixed(2));
    expect(row).toHaveTextContent(data.decomposition.deductions.deposition.toFixed(1));
    expect(document.querySelector(".drivers-raw li")?.textContent).toBe(data.top_drivers[0]); // original API text
    expect(screen.getByText("Missing layers").nextSibling?.textContent).toBe("D3");
    expect(screen.getByText("Thin layers").nextSibling?.textContent).toBe("S6, P4");
  });

  it("'Compare predictions': Model A/B, experimental PU bagging, GA reference and caveats", async () => {
    ready(data);
    const pu = data.ml.model_PUBAG!;
    const ga = screen.getByText("GA comprehensive");
    expect(ga).not.toBeVisible();
    await userEvent.click(screen.getByText("Compare predictions"));
    expect(ga).toBeVisible();
    expect(ga.nextSibling?.textContent).toBe(data.reference.ga_potential.comprehensive.final.toFixed(3));
    expect(screen.getByText("Model A (comparison)")).toBeVisible();
    expect(screen.getByText("PU bagging (experimental)")).toBeVisible();
    expect(document.querySelector(".pu-drivers li")?.textContent).toBe(pu.top_drivers![0]);
    expect(screen.getByText(/Not calibrated predictive uncertainty/)).toBeVisible();
    expect(screen.getByText(data.reference.note)).toBeVisible();
  });

  it("'Advanced technical details': decomposition, floor, layer points, cell id, versions, attribution methods", async () => {
    ready(data);
    expect(screen.getByText(data.decomposition.identity!)).not.toBeVisible();
    await userEvent.click(screen.getByText("Advanced technical details"));
    expect(screen.getByText(data.decomposition.identity!)).toBeVisible();
    expect(screen.getByText("No-evidence floor")).toBeVisible();
    expect(screen.getByText(data.cell_id)).toBeVisible();
    expect(screen.getByText(data.model_version)).toBeVisible();
    expect(screen.getByText(/integrated gradients/)).toBeVisible();
  });

  it("says the inspector shows the served baseline when the map shows another layer", () => {
    ready(data, { base: "model_PUBAG" });
    expect(screen.getByRole("note")).toHaveTextContent(/Map shows PU bagging .*served geological baseline/);
  });
});

describe("TargetList", () => {
  it("renders targets as buttons and selects by click and keyboard", async () => {
    const onSelect = vi.fn();
    render(<TargetList state={{ status: "ready", targets }} onSearch={vi.fn()} onSelect={onSelect} />);
    const buttons = within(screen.getByRole("list")).getAllByRole("button");
    expect(buttons).toHaveLength(targets.length);
    await userEvent.click(buttons[0]!);
    expect(onSelect).toHaveBeenCalledWith(targets[0]);
    buttons[1]!.focus();
    await userEvent.keyboard("{Enter}");
    expect(onSelect).toHaveBeenLastCalledWith(targets[1]);
  });

  it("submits filters from a collapsed section whose summary shows the applied settings", async () => {
    const onSearch = vi.fn();
    const { rerender } = render(<TargetList state={{ status: "loading" }} onSearch={onSearch} onSelect={vi.fn()} />);
    const filters = screen.getByText("Filters", { selector: "summary", exact: false });
    expect(filters).toHaveTextContent("10 targets · min. 10 km from deposits");
    const count = screen.getByLabelText("Number of Targets");
    expect(count).not.toBeVisible(); // collapsed by default
    await userEvent.click(filters);
    expect(count).toBeVisible();
    expect(screen.getByLabelText("Min. distance from known deposits (km)")).toBeVisible(); // short visible label
    expect(screen.getByText("Min. distance", { exact: false, selector: "label" })).toBeVisible();
    await userEvent.clear(count);
    await userEvent.type(count, "5");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(onSearch).toHaveBeenCalledWith(5, 10);
    expect(filters).toHaveTextContent("5 targets · min. 10 km from deposits");
    // native validation blocks out-of-range values (API max 50)
    await userEvent.clear(count);
    await userEvent.type(count, "51");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(count).toBeInvalid();
    rerender(<TargetList state={{ status: "error", error: new ApiError(503, "x") }} onSearch={onSearch}
      onSelect={vi.fn()} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/run_all/);
  });
});

describe("Legend, controls, ask, footer", () => {
  it("always states the ranking note and shows the active layer", () => {
    render(<Legend base={layers.find((l) => l.name === "score")} overlays={[layers.find((l) => l.name === "confidence")!]} />);
    expect(screen.getByText("Relative ranking, not probability.")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /viridis colour ramp/ })).toBeInTheDocument();
    expect(screen.getByText("medium")).toBeInTheDocument();
  });

  it("collapsing the legend keeps the ranking note and the coverage overlay key visible", async () => {
    render(<Legend base={layers.find((l) => l.name === "score")} overlays={[layers.find((l) => l.name === "confidence")!]} />);
    await userEvent.click(screen.getByRole("button", { name: "Hide" }));
    expect(screen.getByRole("button", { name: "Show" })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("Relative ranking, not probability.")).toBeVisible();
    expect(screen.getByText("medium")).toBeVisible(); // confidence key: never hidden (CLAUDE.md §10)
    expect(screen.queryByRole("img", { name: /viridis colour ramp/ })).toBeNull(); // base ramp collapsed
  });

  it("switches base layer and toggles overlays", async () => {
    const onBase = vi.fn();
    const onOverlay = vi.fn();
    render(<LayerControls layers={layers} base="score" onBase={onBase} overlays={{ confidence: false, uncertainty: false, pubag_disagreement: false }}
      onOverlay={onOverlay} opacity={0.7} onOpacity={vi.fn()} baseOpacity={0.8} onBaseOpacity={vi.fn()} />);
    await userEvent.click(screen.getByRole("radio", { name: "Deposition component" }));
    expect(onBase).toHaveBeenCalledWith("component_deposition");
    await userEvent.click(screen.getByRole("checkbox", { name: "Coverage / confidence" }));
    expect(onOverlay).toHaveBeenCalledWith("confidence", true);
  });

  it("has separate main-layer and overlay opacity controls", () => {
    const onOpacity = vi.fn();
    const onBaseOpacity = vi.fn();
    render(<LayerControls layers={layers} base="score" onBase={vi.fn()} overlays={{ confidence: false, uncertainty: false, pubag_disagreement: false }}
      onOverlay={vi.fn()} opacity={0.7} onOpacity={onOpacity} baseOpacity={0.8} onBaseOpacity={onBaseOpacity} />);
    const main = screen.getByRole("slider", { name: "Main layer opacity" });
    const over = screen.getByRole("slider", { name: "Overlay opacity" });
    expect(main).toHaveValue("0.8");
    expect(screen.getByText("80%")).toBeVisible();
    fireEvent.change(main, { target: { value: "0.5" } });
    expect(onBaseOpacity).toHaveBeenCalledWith(0.5);
    expect(onOpacity).not.toHaveBeenCalled();
    fireEvent.change(over, { target: { value: "0.4" } });
    expect(onOpacity).toHaveBeenCalledWith(0.4);
  });


  it("footer carries the exact attribution", () => {
    render(<Footer />);
    expect(screen.getByText("Contains data from Geoscience Australia, licensed under CC BY 4.0.")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/Murr et al\. \(2019\)/);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/Huston et al\. \(2021; 2024 update\)/);
  });
});
