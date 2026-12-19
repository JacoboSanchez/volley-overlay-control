import { useRef, type ReactNode } from 'react';

export interface TabItem<K extends string> {
  key: K;
  label: string;
}

/** A WAI-ARIA tab list: roving tabindex (Tab reaches the selected tab, the
 *  arrow keys / Home / End move between them and select as they go). Each tab
 *  gets the id ``<idPrefix>-<key>``; render the content in a {@link TabPanel}
 *  given the same ``idPrefix`` and ``panelId`` so the two name each other. */
export default function TabList<K extends string>({
  tabs,
  value,
  onChange,
  idPrefix,
  panelId,
  ariaLabel,
}: {
  tabs: readonly TabItem<K>[];
  value: K;
  onChange: (next: K) => void;
  idPrefix: string;
  panelId: string;
  ariaLabel: string;
}) {
  const refs = useRef<Partial<Record<K, HTMLButtonElement | null>>>({});

  function onKeyDown(e: React.KeyboardEvent) {
    const i = tabs.findIndex((x) => x.key === value);
    const next =
      e.key === 'ArrowRight'
        ? tabs[(i + 1) % tabs.length]
        : e.key === 'ArrowLeft'
          ? tabs[(i + tabs.length - 1) % tabs.length]
          : e.key === 'Home'
            ? tabs[0]
            : e.key === 'End'
              ? tabs[tabs.length - 1]
              : undefined;
    if (!next) return;
    e.preventDefault();
    if (next.key !== value) onChange(next.key);
    refs.current[next.key]?.focus();
  }

  return (
    <div className="acc-tabs" role="tablist" aria-label={ariaLabel}>
      {tabs.map((tab) => (
        <button
          key={tab.key}
          ref={(el) => {
            refs.current[tab.key] = el;
          }}
          type="button"
          role="tab"
          id={`${idPrefix}-${tab.key}`}
          aria-selected={value === tab.key}
          aria-controls={panelId}
          tabIndex={value === tab.key ? 0 : -1}
          className={`acc-tab${value === tab.key ? ' is-active' : ''}`}
          onClick={() => {
            if (tab.key !== value) onChange(tab.key);
          }}
          onKeyDown={onKeyDown}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

/** The panel of a {@link TabList}, named by its selected tab. */
export function TabPanel<K extends string>({
  idPrefix,
  panelId,
  value,
  children,
}: {
  idPrefix: string;
  panelId: string;
  value: K;
  children: ReactNode;
}) {
  return (
    <div role="tabpanel" id={panelId} aria-labelledby={`${idPrefix}-${value}`}>
      {children}
    </div>
  );
}
