import type { Explanation } from "../api/client";

/** Explanation-panel state machine: one request in flight at a time; stale responses are ignored. */
export type SelectionState =
  | { status: "idle" }
  | { status: "loading"; requestId: number; lat: number; lon: number }
  | { status: "ready"; requestId: number; lat: number; lon: number; data: Explanation }
  | { status: "error"; requestId: number; lat: number; lon: number; error: unknown };

export type SelectionAction =
  | { type: "request"; requestId: number; lat: number; lon: number }
  | { type: "success"; requestId: number; data: Explanation }
  | { type: "failure"; requestId: number; error: unknown }
  | { type: "clear" };

export const initialSelection: SelectionState = { status: "idle" };

export function selectionReducer(state: SelectionState, action: SelectionAction): SelectionState {
  switch (action.type) {
    case "request":
      return { status: "loading", requestId: action.requestId, lat: action.lat, lon: action.lon };
    case "success":
      if (state.status !== "loading" || state.requestId !== action.requestId) return state;
      return { ...state, status: "ready", data: action.data };
    case "failure":
      if (state.status !== "loading" || state.requestId !== action.requestId) return state;
      return { ...state, status: "error", error: action.error };
    case "clear":
      return initialSelection;
  }
}
