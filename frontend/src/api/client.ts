/**
 * The ONLY place the UI talks to the backend (CLAUDE.md §10). Types are generated from the API's
 * OpenAPI schema (`npm run gen:api`), so a backend contract change breaks `tsc` here.
 */
import type { FeatureCollection, Point } from "geojson";
import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export const API_BASE = "/api";

export type Explanation = components["schemas"]["Explanation"];
export type TargetsResponse = components["schemas"]["TargetsResponse"];
export type Target = components["schemas"]["Target"];
export type LayerInfo = components["schemas"]["LayerInfo"];
export type Health = components["schemas"]["Health"];
export type Driver = components["schemas"]["Driver"];
export type ComponentName = Driver["component"];
export type AskResponse = components["schemas"]["AskResponse"];
export type Citation = components["schemas"]["Citation"];

export interface DepositProps {
  name: string;
  principal_group: string | null;
  principal_type: string | null;
  strict_iocg: boolean;
  cell_id: string;
}
export type DepositCollection = FeatureCollection<Point, DepositProps>;

/** HTTP error carrying the API status code and its `detail` message. */
export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// Absolute base (same origin) so the client also works where Request rejects relative URLs (tests).
const client = createClient<paths>({
  baseUrl: new URL(API_BASE, globalThis.location?.origin ?? "http://localhost").toString(),
  fetch: (request) => globalThis.fetch(request), // resolved per call (lets tests stub the network)
});

function detailOf(error: unknown): string {
  if (error && typeof error === "object" && "detail" in error) {
    const d = (error as { detail: unknown }).detail;
    return typeof d === "string" ? d : JSON.stringify(d);
  }
  return "request failed";
}

async function unwrap<T>(p: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  let res: { data?: T; error?: unknown; response: Response };
  try {
    res = await p;
  } catch (e) {
    throw new ApiError(0, `API unreachable (${e instanceof Error ? e.message : String(e)})`);
  }
  if (!res.response.ok || res.data === undefined) {
    throw new ApiError(res.response.status, detailOf(res.error));
  }
  return res.data;
}

export const getHealth = () => unwrap<Health>(client.GET("/health"));

export const getLayers = () => unwrap<LayerInfo[]>(client.GET("/layers"));

export const getExplanation = (lat: number, lon: number) =>
  unwrap<Explanation>(client.GET("/explain", { params: { query: { lat, lon } } }));

export const getTargets = (n: number, minKmFromKnown: number) =>
  unwrap<TargetsResponse>(
    client.GET("/targets", { params: { query: { n, min_km_from_known: minKmFromKnown } } }),
  );

export const getDeposits = () =>
  unwrap<unknown>(client.GET("/layers/deposits.geojson")).then((d) => d as DepositCollection);

export type AskTurn = components["schemas"]["AskTurn"];

/** Grounded analyst. `context` is the map-selected cell ("this cell" / "here"); `history` holds earlier
 * turns of THIS conversation (the server re-fetches every fact with tools; history is context only). */
export const askAnalyst = (
  question: string,
  context?: { lat: number; lon: number } | null,
  history: AskTurn[] = [],
) => unwrap<AskResponse>(client.POST("/ask", { body: { question, context: context ?? null, history } }));

/** URL of a pre-rendered overlay PNG (loaded by MapLibre as an image source). */
export const layerImageUrl = (name: string) => `${API_BASE}/layers/${encodeURIComponent(name)}.png`;

export type Meta = components["schemas"]["Meta"];
export const getMeta = () => unwrap<Meta>(client.GET("/meta"));
