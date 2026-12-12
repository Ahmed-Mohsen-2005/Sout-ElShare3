"use client";
import clsx from "clsx";
import { useRef } from "react";
import { useLang } from "@/lib/i18n";
import { nextTab } from "@/lib/tabKeys";

// WAI-ARIA tabs (issue #113): one tab stop (roving tabIndex), arrow keys in the reading direction, Home/End, and each
// tab controls the panel below it. Selecting follows focus, as the panels are cheap to switch.
export function Tabs({ id, items, value, onChange, label, variant = "underline", className }: {
  id: string;
  items: { key: string; label: React.ReactNode }[];
  value: number;
  onChange: (i: number) => void;
  label: string;
  variant?: "underline" | "pill";
  className?: string;
}) {
  const { lang } = useLang();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: React.KeyboardEvent, i: number) => {
    const n = nextTab(e.key, i, items.length, lang === "ar");
    if (n === null) return;
    e.preventDefault();
    onChange(n);
    refs.current[n]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className={clsx(variant === "underline" ? "flex flex-wrap border-b border-line" : "flex flex-wrap gap-1", className)}>
      {items.map((t, i) => {
        const on = i === value;
        return (
          <button key={t.key} ref={(el) => { refs.current[i] = el; }} type="button" role="tab" id={`${id}-tab-${i}`}
            aria-selected={on} aria-controls={`${id}-panel`} tabIndex={on ? 0 : -1}
            onClick={() => onChange(i)} onKeyDown={(e) => onKey(e, i)} dir="auto"
            className={variant === "underline"
              ? clsx("-mb-px border-b-2 px-3 py-2 text-[13px]", on ? "border-brand font-medium text-ink" : "border-transparent text-muted hover:text-ink")
              : clsx("h-8 rounded-md px-3", on ? "bg-subtle font-medium text-ink ring-1 ring-line" : "text-muted hover:text-ink")}>
            {t.label}
          </button>
        );
      })}
    </div>
  );
}

/** The content the tabs switch. */
export function TabPanel({ id, value, children, className }: { id: string; value: number; children: React.ReactNode; className?: string }) {
  return <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-tab-${value}`} className={className}>{children}</div>;
}
