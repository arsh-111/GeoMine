import { describe, expect, it, vi } from "vitest";
import explain from "../test/fixtures/explain_cloncurry.json";
import { ApiError, getExplanation, getTargets, layerImageUrl } from "./client";

function stubFetch(status: number, body: unknown) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      calls.push(input instanceof Request ? input.url : String(input));
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    }),
  );
  return calls;
}

describe("typed API client", () => {
  it("calls /api/explain with lat/lon and returns typed data", async () => {
    const calls = stubFetch(200, explain);
    const d = await getExplanation(-20.7, 140.5);
    expect(d.cell_id).toBe("c_374_399");
    expect(calls).toHaveLength(1);
    const url = new URL(calls[0]!);
    expect(url.pathname).toBe("/api/explain");
    expect(url.searchParams.get("lat")).toBe("-20.7");
    expect(url.searchParams.get("lon")).toBe("140.5");
  });

  it("passes target filters", async () => {
    const calls = stubFetch(200, { targets: [] });
    await getTargets(5, 10);
    const url = new URL(calls[0]!);
    expect(url.pathname).toBe("/api/targets");
    expect(url.searchParams.get("n")).toBe("5");
    expect(url.searchParams.get("min_km_from_known")).toBe("10");
  });

  it("raises ApiError with status and detail", async () => {
    stubFetch(404, { detail: "outside the valid 2 km grid" });
    await expect(getExplanation(-15, 131)).rejects.toMatchObject({ status: 404, message: /grid/ });
    stubFetch(503, { detail: "artefacts not available" });
    await expect(getExplanation(-20, 140)).rejects.toBeInstanceOf(ApiError);
  });

  it("turns network failures into status 0", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    await expect(getExplanation(-20, 140)).rejects.toMatchObject({ status: 0 });
  });

  it("builds overlay image URLs under /api", () => {
    expect(layerImageUrl("score")).toBe("/api/layers/score.png");
  });
});
