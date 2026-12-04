/**
 * Placeholder for the grounded analyst (POST /ask arrives in Phase 6). The props are the hook the
 * Phase 6 implementation will fill: provider (from /health) and an optional ask handler.
 */
export interface AskPanelProps {
  provider?: string;
  onAsk?: (question: string) => void;
}

export function AskPanel({ provider, onAsk }: AskPanelProps) {
  const enabled = typeof onAsk === "function";
  return (
    <details className="card ask">
      <summary>Ask the analyst</summary>
      <p className="small">
        {enabled ? "Answers use only API tool results." : "The grounded analyst is added in Phase 6."} Active
        provider: <code>{provider ?? "unknown"}</code>.
      </p>
      <label htmlFor="ask-q" className="small">Question</label>
      <textarea id="ask-q" rows={2} disabled={!enabled} placeholder="e.g. Why does Cloncurry score high?" />
      <button type="button" disabled={!enabled}>Ask</button>
    </details>
  );
}
