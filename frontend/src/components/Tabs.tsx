import { type KeyboardEvent, type ReactNode, useRef } from "react";

export interface TabDef<K extends string> {
  key: K;
  label: ReactNode;
  panel: ReactNode;
}

/**
 * WAI-ARIA tabs. Every panel stays mounted (inactive ones are `hidden`), so component state such as an
 * analyst answer survives switching tabs. Arrow keys / Home / End move between tabs.
 */
export function Tabs<K extends string>({ id, label, tabs, active, onChange }: {
  id: string;
  label: string;
  tabs: TabDef<K>[];
  active: K;
  onChange: (k: K) => void;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, i: number) => {
    const n = tabs.length;
    const next = { ArrowRight: (i + 1) % n, ArrowLeft: (i - 1 + n) % n, Home: 0, End: n - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    onChange(tabs[next]!.key);
    refs.current[next]?.focus();
  };
  return (
    <div className="tabs">
      <div role="tablist" aria-label={label} className="tablist">
        {tabs.map((t, i) => (
          <button
            key={t.key}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`${id}-tab-${t.key}`}
            aria-selected={t.key === active}
            aria-controls={`${id}-panel-${t.key}`}
            tabIndex={t.key === active ? 0 : -1}
            className="tab"
            onClick={() => onChange(t.key)}
            onKeyDown={(e) => onKey(e, i)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tabs.map((t) => (
        <div
          key={t.key}
          role="tabpanel"
          id={`${id}-panel-${t.key}`}
          aria-labelledby={`${id}-tab-${t.key}`}
          hidden={t.key !== active}
          className="tabpanel"
          tabIndex={0}
        >
          {t.panel}
        </div>
      ))}
    </div>
  );
}
