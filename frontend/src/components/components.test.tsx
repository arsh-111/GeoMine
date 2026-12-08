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

describe("ExplainPanel", () => {
  it("shows score, percentile, 4 component bars, 3 drivers, coverage, GA reference, model version", () => {
    render(<ExplainPanel state={{ status: "ready", requestId: 1, lat: -20.7, lon: 140.5, data }} />);
    expect(screen.getByLabelText(/Score 44\.4 out of 100/)).toBeInTheDocument();
    expect(screen.getByText("p91")).toBeInTheDocument();
    expect(screen.getAllByRole("meter")).toHaveLength(4);
    const drivers = document.querySelectorAll(".drivers li");
    expect(drivers).toHaveLength(3);
    expect(drivers[0]?.textContent).toBe(data.top_drivers[0]);
    expect(screen.getByLabelText(`Confidence ${data.coverage.confidence}`)).toBeInTheDocument();
    expect(screen.getByText("GA comprehensive").nextSibling?.textContent).toBe(
      data.reference.ga_potential.comprehensive.final.toFixed(3),
    );
    expect(screen.getByText(data.model_version)).toBeInTheDocument();
    expect(screen.getByText("Relative ranking, not probability.")).toBeInTheDocument();
  });

  it("shows PU bagging as a separate, labelled comparison and names the model the map shows", () => {
    render(
      <ExplainPanel state={{ status: "ready", requestId: 1, lat: -20.7, lon: 140.5, data }} base="model_PUBAG" />,
    );
    const pu = data.ml.model_PUBAG!;
    expect(document.querySelectorAll(".pu-drivers li")).toHaveLength(3);
    expect(document.querySelector(".pu-drivers li")?.textContent).toBe(pu.top_drivers![0]);
    expect(screen.getByText(/Map shows PU bagging/)).toBeInTheDocument();
    expect(screen.getByText(/not calibrated/i)).toBeInTheDocument();
  });

  it("has loading and error states", () => {
    const { rerender } = render(<ExplainPanel state={{ status: "loading", requestId: 1, lat: 0, lon: 0 }} />);
    expect(screen.getByLabelText("Loading explanation")).toHaveAttribute("aria-busy", "true");
    rerender(
      <ExplainPanel state={{ status: "error", requestId: 1, lat: 0, lon: 0, error: new ApiError(404, "x") }} />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/outside the 2 km grid/);
  });

  it("lists missing / thin layers and reasons when present", () => {
    const thin: Explanation = {
      ...data,
      coverage: { ...data.coverage, confidence: "low", missing_layers: ["D3"], thin_layers: ["S6", "P4"],
        reasons: ["missing layer(s) D3 (no AusREM data in this cell)"] },
    };
    render(<ExplainPanel state={{ status: "ready", requestId: 1, lat: 0, lon: 0, data: thin }} />);
    expect(screen.getByText("Missing layers").nextSibling?.textContent).toBe("D3");
    expect(screen.getByText("Thin layers").nextSibling?.textContent).toBe("S6, P4");
    expect(screen.getByText(/no AusREM data/)).toBeInTheDocument();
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
    expect(screen.getByLabelText("Loading targets")).toBeInTheDocument();
    const summary = screen.getByText("Filters: 10 targets · at least 10 km from known deposits");
    expect(screen.getByLabelText("Number of targets")).not.toBeVisible(); // collapsed by default
    await userEvent.click(summary);
    const count = screen.getByLabelText("Number of targets");
    expect(count).toBeVisible();
    await userEvent.clear(count);
    await userEvent.type(count, "5");
    await userEvent.click(screen.getByRole("button", { name: "Update" }));
    expect(onSearch).toHaveBeenCalledWith(5, 10);
    expect(screen.getByText("Filters: 5 targets · at least 10 km from known deposits")).toBeVisible();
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
