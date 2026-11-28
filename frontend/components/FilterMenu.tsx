"use client";

import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";
import { useDialogFocus } from "@/components/useDialogFocus";

// The panel's width from sm up (w-80), with a little air beside it.
const PANEL_ROOM_PX = 320 + 16;

interface Props {
  label: string;
  /** What's chosen, shown on the button: a count of values or a short range. */
  summary?: string;
  /** The panel; `close` shuts it after applying. Built only while open, so it starts from what's applied. */
  children: (close: () => void) => ReactNode;
}

/** A filter button that opens a small panel under it, the way shopping sites do. */
export default function FilterMenu({ label, summary, children }: Props) {
  const [open, setOpen] = useState(false);
  const [fromEnd, setFromEnd] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  const active = Boolean(summary);

  const toggle = (event: ReactMouseEvent<HTMLButtonElement>) => {
    // The panel hangs from the button's starting edge and reaches toward the row's end. A
    // button near the end of its row has no room for that, and the panel would leave the
    // screen: there it hangs from the button's other edge.
    const button = event.currentTarget.getBoundingClientRect();
    const rightToLeft = getComputedStyle(event.currentTarget).direction === "rtl";
    setFromEnd((rightToLeft ? button.right : window.innerWidth - button.left) < PANEL_ROOM_PX);
    setOpen((now) => !now);
  };

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-expanded={open}
        onClick={toggle}
        className={`chip ${active ? "is-on" : ""}`}
      >
        {label}
        {summary && (
          <span className="badge badge-gold" dir="ltr">
            {summary}
          </span>
        )}
        <svg viewBox="0 0 12 12" aria-hidden className={`size-3 transition-transform ${open ? "rotate-180" : ""}`}>
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>
      {open && (
        <>
          {/* On phones the panel is a sheet from the bottom, over the page and the side menu. */}
          <div aria-hidden onClick={() => setOpen(false)} className="fixed inset-0 z-50 bg-navy/30 sm:hidden" />
          <MenuPanel label={label} fromEnd={fromEnd}>
            {children(() => setOpen(false))}
          </MenuPanel>
        </>
      )}
    </div>
  );
}

/** The open panel. Its own component so the keyboard's share (see useDialogFocus) starts when
 * it opens and ends when it shuts. */
function MenuPanel({ label, fromEnd, children }: { label: string; fromEnd: boolean; children: ReactNode }) {
  const panel = useRef<HTMLDivElement>(null);
  useDialogFocus(panel);

  return (
    <div
      ref={panel}
      role="dialog"
      aria-label={label}
      // Takes the focus itself: several panels open on a search box, and focusing that would
      // raise a phone's keyboard over the sheet.
      tabIndex={-1}
      className={`z-50 border border-line bg-white p-4 shadow-xl outline-none max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:max-h-[80vh] max-sm:overflow-y-auto max-sm:rounded-t-2xl max-sm:pb-6 sm:absolute sm:top-full sm:mt-2 sm:w-80 sm:rounded-xl ${
        fromEnd ? "sm:end-0" : "sm:start-0"
      }`}
    >
      <p className="mb-3 text-base font-bold text-navy sm:hidden">{label}</p>
      {children}
    </div>
  );
}

/** The panel's footer: clear what's ticked, or apply it. */
export function MenuActions({ onClear, onApply }: { onClear: () => void; onApply: () => void }) {
  return (
    <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3">
      <button type="button" onClick={onClear} className="text-sm font-medium text-slate-500 hover:text-navy">
        مسح
      </button>
      <button
        type="button"
        onClick={onApply}
        className="btn btn-primary text-sm"
      >
        تطبيق
      </button>
    </div>
  );
}

export function QuickChoice({ label, chosen, onClick }: { label: string; chosen: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={chosen}
      className={`chip chip-sm ${chosen ? "is-on" : ""}`}
    >
      {label}
    </button>
  );
}
