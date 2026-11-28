"use client";

import { useState, type ReactNode } from "react";

interface Props {
  /** How many filters are on, shown on the button so a folded box still says it is narrowing the list. */
  count: number;
  /** The search row, always shown. A part of it can fold with the filters by carrying the same
   * class as the box below. */
  search: ReactNode;
  /** The filters, folded away on a phone until asked for. */
  children: ReactNode;
}

/**
 * On a phone the search box and every filter together fill the first screen, and the listings
 * start below it. This keeps the search row and folds the rest behind one "تصفية" button; from
 * md up nothing is folded and the button is gone.
 */
export default function FilterCollapse({ count, search, children }: Props) {
  const [open, setOpen] = useState(false);

  return (
    <div className="group" data-open={open}>
      {search}
      <button
        type="button"
        aria-expanded={open}
        aria-controls="list-filters"
        onClick={() => setOpen((now) => !now)}
        className="chip mb-3 w-full justify-center md:hidden"
      >
        تصفية
        {count > 0 && <span className="badge badge-gold">{count}</span>}
        <svg viewBox="0 0 12 12" aria-hidden className={`size-3 transition-transform ${open ? "rotate-180" : ""}`}>
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>
      <div id="list-filters" className="max-md:group-data-[open=false]:hidden">
        {children}
      </div>
    </div>
  );
}
