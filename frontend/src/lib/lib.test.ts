import { describe, expect, it } from "vitest";
import { ApiError } from "../api/client";
import layers from "../test/fixtures/layers.json";
import { ATTRIBUTION, errorMessage, fmtCoord, fmtPercentile, fmtPoints, fmtScore } from "./format";
import { BASE_LAYERS, gradientCss, OVERLAY_LAYERS, parseLegend } from "./legend";

describe("format", () => {
  it("formats scores, percentiles, points and coordinates", () => {
    expect(fmtScore(44.3719)).toBe("44.4");
    expect(fmtPercentile(91.9)).toBe("p91");
    expect(fmtPoints(13.24)).toBe("+13.2 pts");
    expect(fmtPoints(-37.0)).toBe("−37.0 pts");
    expect(fmtCoord(-20.7, 140.5)).toBe("20.700°S, 140.500°E");
  });

  it("uses the exact required attribution", () => {
    expect(ATTRIBUTION).toBe("Contains data from Geoscience Australia, licensed under CC BY 4.0.");
  });

  it("maps API errors to plain messages", () => {
    expect(errorMessage(new ApiError(404, "x"))).toMatch(/outside the 2 km grid/);
    expect(errorMessage(new ApiError(503, "x"))).toMatch(/run_all\.py/);
    expect(errorMessage(new ApiError(422, "bad lat"))).toBe("Invalid request: bad lat");
    const range = '[{"type":"greater_than_equal","loc":["query","lat"],"msg":"Input should be >= -22.55"}]';
    expect(errorMessage(new ApiError(422, range))).toMatch(/outside the study area/);
    expect(errorMessage(new ApiError(0, "x"))).toMatch(/unreachable/);
    expect(errorMessage(new Error("boom"))).toBe("boom");
  });
});

describe("legend", () => {
  it("parses every legend served by the real API", () => {
    for (const l of layers) expect(() => parseLegend(l)).not.toThrow();
    const names = layers.map((l) => l.name);
    for (const n of [...BASE_LAYERS, ...OVERLAY_LAYERS]) expect(names).toContain(n);
  });

  it("builds a gradient with stops at their value positions", () => {
    const l = parseLegend(layers.find((x) => x.name === "score")!);
    expect(l.type).toBe("continuous");
    if (l.type !== "continuous") return;
    const css = gradientCss(l);
    expect(css.startsWith("linear-gradient(to right, #440154 0.0%")).toBe(true);
    expect(css.endsWith("#fde725 100.0%)")).toBe(true);
  });

  it("parses categorical confidence legend and rejects malformed ones", () => {
    const c = parseLegend(layers.find((x) => x.name === "confidence")!);
    expect(c.type === "categorical" && c.items.map((i) => i.label)).toEqual(["high", "medium", "low"]);
    expect(() => parseLegend({ name: "x", legend: { type: "continuous", stops: [] } })).toThrow(/malformed/);
  });
});
