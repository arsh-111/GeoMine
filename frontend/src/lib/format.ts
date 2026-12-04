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
