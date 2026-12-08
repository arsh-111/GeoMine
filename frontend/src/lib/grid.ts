/** The served 2 km grid (from /meta.grid) and the EPSG:3577 -> EPSG:4283 inverse needed to draw a cell's true
 * outline on the map. Pure functions; tested against cell centres returned by /explain. */

export interface Grid {
  cellSize: number; // metres
  xMin: number; // EPSG:3577 left edge
  yMax: number; // EPSG:3577 top edge
}

/** Validate the untyped /meta.grid dict; null if anything needed is missing (the outline is then not drawn). */
export function parseGrid(g: Record<string, unknown> | undefined): Grid | null {
  const cellSize = Number(g?.cell_size_m);
  const xMin = Number(g?.x_min);
  const yMax = Number(g?.y_max);
  return [cellSize, xMin, yMax].every(Number.isFinite) && cellSize > 0 ? { cellSize, xMin, yMax } : null;
}

// GDA94 / Australian Albers (EPSG:3577): GRS80, standard parallels -18 / -36, origin 0 / 132 E, no false offsets.
const A = 6378137;
const F = 1 / 298.257222101;
const E2 = F * (2 - F);
const E = Math.sqrt(E2);
const RAD = Math.PI / 180;
const LON0 = 132 * RAD;

const m = (phi: number) => Math.cos(phi) / Math.sqrt(1 - E2 * Math.sin(phi) ** 2);
const q = (phi: number) => {
  const s = Math.sin(phi);
  return (1 - E2) * (s / (1 - E2 * s * s) - (1 / (2 * E)) * Math.log((1 - E * s) / (1 + E * s)));
};
const [M1, M2, Q1, Q2] = [m(-18 * RAD), m(-36 * RAD), q(-18 * RAD), q(-36 * RAD)];
const N = (M1 * M1 - M2 * M2) / (Q2 - Q1);
const C = M1 * M1 + N * Q1;
const RHO0 = (A * Math.sqrt(C - N * q(0))) / N;
const QP = q(Math.PI / 2);

/** Inverse Albers equal-area conic on the ellipsoid (Snyder 1987, eqs. 14-19, 3-18). Returns [lon, lat] degrees. */
export function albersToLonLat(x: number, y: number): [number, number] {
  const sign = N < 0 ? -1 : 1; // n < 0 here (southern standard parallels): Snyder reverses the signs
  const rho = sign * Math.hypot(x, RHO0 - y);
  const theta = Math.atan2(sign * x, sign * (RHO0 - y));
  const qv = (C - (rho * rho * N * N) / (A * A)) / N;
  const beta = Math.asin(Math.max(-1, Math.min(1, qv / QP)));
  const e4 = E2 * E2;
  const e6 = e4 * E2;
  const phi = beta
    + (E2 / 3 + (31 * e4) / 180 + (517 * e6) / 5040) * Math.sin(2 * beta)
    + ((23 * e4) / 360 + (251 * e6) / 3780) * Math.sin(4 * beta)
    + ((761 * e6) / 45360) * Math.sin(6 * beta);
  return [(LON0 + theta / N) / RAD, phi / RAD];
}

/** Row/column from a "c_{row}_{col}" id, or null. */
export function parseCellId(id: string): { row: number; col: number } | null {
  const mm = /^c_(\d+)_(\d+)$/.exec(id);
  return mm ? { row: Number(mm[1]), col: Number(mm[2]) } : null;
}

/** The cell's centre [lon, lat]. */
export function cellCentre(grid: Grid, row: number, col: number): [number, number] {
  return albersToLonLat(grid.xMin + (col + 0.5) * grid.cellSize, grid.yMax - (row + 0.5) * grid.cellSize);
}

/** Closed ring [lon, lat][] of the cell's four corners. shortcut: straight edges between projected corners; the
 * true edges curve by far less than a pixel at 2 km, densify if cells ever get much larger. */
export function cellRing(grid: Grid, row: number, col: number): [number, number][] {
  const x0 = grid.xMin + col * grid.cellSize;
  const y0 = grid.yMax - row * grid.cellSize;
  const s = grid.cellSize;
  const ring = [[x0, y0], [x0 + s, y0], [x0 + s, y0 - s], [x0, y0 - s], [x0, y0]] as const;
  return ring.map(([x, y]) => albersToLonLat(x, y));
}
