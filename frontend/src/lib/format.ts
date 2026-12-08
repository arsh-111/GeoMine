import { ApiError, type ComponentName } from "../api/client";

export const COMPONENTS: ComponentName[] = ["source", "energy", "pathway", "deposition"];

/** Required everywhere the score is shown (CLAUDE.md rule 8). */
export const RANKING_NOTE = "Relative ranking, not probability.";

export const ATTRIBUTION =
  "Contains data from Geoscience Australia, licensed under CC BY 4.0.";
export const CITATIONS =
  "Murr et al. (2019) IOCG mineral potential assessment, Tennant Creek - Mount Isa; " +
  "Huston et al. (2021; 2024 update) Major Australian mineral deposits.";

export const fmtScore = (v: number) => v.toFixed(1);
export const fmtPercentile = (v: number) => `p${Math.floor(v)}`;
export const fmtPoints = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)} pts`;
export const fmtCoord = (lat: number, lon: number) =>
  `${Math.abs(lat).toFixed(3)}°${lat < 0 ? "S" : "N"}, ${lon.toFixed(3)}°E`;

export const titleCase = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
export const fmtKm = (v: number) => `${v < 10 ? v.toFixed(1) : v.toFixed(0)} km`;
/** Points a component removes from 100; 0 prints as "0" (no sign), never "+0.0". */
export const fmtPointsLost = (v: number) => (Math.abs(v) < 0.05 ? "0" : v.toFixed(1));

/** A driver string from the API, split for display. The API format is
 * "<±points> pts (<component>): [<code> - ]<description>[ [<source layer>]]". */
export interface DriverParts {
  points: number;
  component: string;
  code?: string;
  text: string;
  source?: string;
}

const DRIVER = /^([+\-−]?\d+(?:\.\d+)?) pts \(([a-z]+)\): (.+)$/;
const CODE = /^([A-Z]\d+[A-Za-z0-9]*) - (.+)$/;
const SOURCE = /^(.*\S)\s+\[([^\]]+)\]$/;

/** Parse an API driver string; returns null if the format is not recognised (callers then show the raw text). */
export function splitDriver(raw: string): DriverParts | null {
  const m = DRIVER.exec(raw.trim());
  if (!m) return null;
  let text = m[3]!;
  let code: string | undefined;
  let source: string | undefined;
  const c = CODE.exec(text);
  if (c) [, code, text] = c as unknown as [string, string, string];
  const s = SOURCE.exec(text);
  if (s) [, text, source] = s as unknown as [string, string, string];
  return { points: Number(m[1]!.replace("−", "-")), component: m[2]!, code, text, source };
}

/** Human message for an API failure (shown in error states). */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 0:
        return "The API is unreachable. Is `docker compose up` running?";
      case 404:
        return "No data here: this point is outside the 2 km grid (GA data footprint).";
      case 422:
        // FastAPI range validation on the clicked coordinates: say it plainly, not as raw JSON
        if (/"loc":\["query","(lat|lon)"\]/.test(err.message)) {
          return "No data here: this point is outside the study area (130.25-142.12°E, 13.11-22.55°S).";
        }
        return `Invalid request: ${err.message}`;
      case 503:
        if (/LLM/.test(err.message)) return `Analyst unavailable: ${err.message}`;
        return "Model artefacts are not available: run step 1 (python scripts/run_all.py) first.";
      default:
        return `API error ${err.status}: ${err.message}`;
    }
  }
  return err instanceof Error ? err.message : String(err);
}
