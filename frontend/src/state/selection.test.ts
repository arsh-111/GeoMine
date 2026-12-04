import { describe, expect, it } from "vitest";
import type { Explanation } from "../api/client";
import explain from "../test/fixtures/explain_cloncurry.json";
import { initialSelection, selectionReducer } from "./selection";

const data = explain as unknown as Explanation;

describe("selectionReducer", () => {
  it("goes idle -> loading -> ready", () => {
    let s = selectionReducer(initialSelection, { type: "request", requestId: 1, lat: -20.7, lon: 140.5 });
    expect(s.status).toBe("loading");
    s = selectionReducer(s, { type: "success", requestId: 1, data });
    expect(s.status === "ready" && s.data.cell_id).toBe("c_374_399");
  });

  it("ignores stale responses from an earlier click", () => {
    let s = selectionReducer(initialSelection, { type: "request", requestId: 1, lat: 0, lon: 0 });
    s = selectionReducer(s, { type: "request", requestId: 2, lat: -20.7, lon: 140.5 });
    const after = selectionReducer(s, { type: "success", requestId: 1, data });
    expect(after).toBe(s);
    expect(selectionReducer(s, { type: "failure", requestId: 1, error: new Error("x") })).toBe(s);
  });

  it("records failures and clears", () => {
    let s = selectionReducer(initialSelection, { type: "request", requestId: 3, lat: 1, lon: 2 });
    s = selectionReducer(s, { type: "failure", requestId: 3, error: new Error("x") });
    expect(s.status).toBe("error");
    expect(selectionReducer(s, { type: "clear" }).status).toBe("idle");
  });
});
