import { type ReactNode, useEffect, useRef } from "react";
import { errorMessage } from "../../lib/format";
import type { BaseLayer, ContinuousLegend } from "../../lib/legend";
import type { SelectionState } from "../../state/selection";
import { EvidenceDetails } from "./EvidenceDetails";
import { LocationOverview } from "./LocationOverview";
import { TechnicalDetails } from "./TechnicalDetails";

export interface LocationPanelProps {
  state: SelectionState;
  /** Colour ramp of the score layer (from /layers), used for the percentile ruler. */
  ramp?: ContinuousLegend;
  /** Main map layer, so the panel can say which model the map shows. */
  base?: BaseLayer;
  /** Shown when the user arrived here from an analyst citation. */
  onBackToAnswer?: () => void;
  /** Shown when nothing is selected (onboarding). */
  idle?: ReactNode;
}

/** Location inspector: overview (always) › "Inspect evidence" › "Technical details" (both collapsed). */
export function LocationPanel({ state, ramp, base = "score", onBackToAnswer, idle }: LocationPanelProps) {
  // Following a citation hides the Ask panel that held keyboard focus: move focus to "Back to answer".
  const back = useRef<HTMLButtonElement>(null);
  const hasBack = onBackToAnswer !== undefined;
  useEffect(() => {
    if (hasBack) back.current?.focus();
  }, [hasBack]);
  return (
    <section aria-labelledby="explain-h" className="pane explain">
      <div className="pane-head">
        <h2 id="explain-h">Location</h2>
        {onBackToAnswer && (
          <button ref={back} type="button" className="link" onClick={onBackToAnswer}>Back to answer</button>
        )}
      </div>
      {/* short status for screen readers instead of re-announcing the whole panel */}
      <p className="sr-only" aria-live="polite">
        {state.status === "loading" && "Loading explanation"}
        {state.status === "ready" &&
          `Explanation loaded: score ${state.data.score.toFixed(1)}, ${state.data.coverage.confidence} confidence`}
        {state.status === "error" && "Explanation failed"}
      </p>
      {state.status === "idle" && (idle ?? (
        <p className="empty">Click a cell on the map or pick a target to see its score and what drives it. Keyboard:
          focus the map and press Enter.</p>
      ))}
      {state.status === "loading" && (
        <div aria-busy="true" aria-label="Loading explanation">
          <div className="skeleton block" />
          <div className="skeleton line" />
          <div className="skeleton line" />
        </div>
      )}
      {state.status === "error" && (
        <p role="alert" className="error">
          {errorMessage(state.error)}
        </p>
      )}
      {state.status === "ready" && (
        <>
          <LocationOverview d={state.data} ramp={ramp} base={base} />
          <EvidenceDetails d={state.data} />
          <TechnicalDetails d={state.data} />
        </>
      )}
    </section>
  );
}
