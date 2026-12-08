import { describe, expect, it } from "vitest";
import meta from "../test/fixtures/meta.json";
import { albersToLonLat, cellCentre, cellRing, parseCellId, parseGrid } from "./grid";

const grid = parseGrid(meta.grid)!;

describe("grid / EPSG:3577 inverse", () => {
  it("reads the grid from /meta and rejects incomplete input", () => {
    expect(grid).toEqual({ cellSize: 2000, xMin: 80000, yMax: -1502000 });
    expect(parseGrid({ cell_size_m: 2000 })).toBeNull();
    expect(parseGrid(undefined)).toBeNull();
  });

  it("maps the projection origin to 132 E, 0 N", () => {
    const [lon, lat] = albersToLonLat(0, 0);
    expect(lon).toBeCloseTo(132, 9);
    expect(lat).toBeCloseTo(0, 9);
  });

  // reference centres: lat / lon returned by the live /explain endpoint for these cells
  it.each([
    ["c_319_304", -19.81186895618937, 138.60688043168622],
    ["c_318_305", -19.792970619187038, 138.62503065401006],
  ])("matches the API's centre of %s to < 1e-7 degrees", (id, lat, lon) => {
    const { row, col } = parseCellId(id)!;
    const [x, y] = cellCentre(grid, row, col);
    expect(Math.abs(x - lon)).toBeLessThan(1e-7);
    expect(Math.abs(y - lat)).toBeLessThan(1e-7);
  });

  it("builds a closed ~2 km ring around the centre", () => {
    const ring = cellRing(grid, 319, 304);
    expect(ring).toHaveLength(5);
    expect(ring[0]).toEqual(ring[4]);
    const [cx, cy] = cellCentre(grid, 319, 304);
    const kmPerDegLat = 110.75;
    const width = Math.abs(ring[1]![0] - ring[0]![0]) * kmPerDegLat * Math.cos((cy * Math.PI) / 180);
    const height = Math.abs(ring[0]![1] - ring[3]![1]) * kmPerDegLat;
    expect(width).toBeGreaterThan(1.9);
    expect(width).toBeLessThan(2.1);
    expect(height).toBeGreaterThan(1.9);
    expect(height).toBeLessThan(2.1);
    const xs = ring.map((p) => p[0]);
    expect(Math.min(...xs) < cx && cx < Math.max(...xs)).toBe(true);
  });

  it("rejects malformed cell ids", () => {
    expect(parseCellId("c_1_2")).toEqual({ row: 1, col: 2 });
    expect(parseCellId("cell-1-2")).toBeNull();
  });
});
