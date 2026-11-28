"use client";

export interface FilterChip {
  key: string;
  label: string;
  remove: () => void;
}

/** The filters that are on, under a staff list's filter menus: each can be taken off by
 * itself, or all at once. */
export default function EmployeeFilterChips({ chips, onClearAll }: { chips: readonly FilterChip[]; onClearAll: () => void }) {
  if (chips.length === 0) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {chips.map((chip) => (
        <span key={chip.key} className="badge badge-gold-soft gap-1 py-1 ps-3 pe-1">
          {chip.label}
          <button
            type="button"
            onClick={chip.remove}
            aria-label={`إزالة ${chip.label}`}
            className="flex size-5 items-center justify-center rounded-full hover:bg-gold/30"
          >
            <svg viewBox="0 0 10 10" aria-hidden className="size-2.5">
              <path d="M2 2l6 6M8 2 2 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
        </span>
      ))}
      <button type="button" onClick={onClearAll} className="text-xs font-bold text-slate-500 underline hover:text-navy">
        مسح الكل
      </button>
    </div>
  );
}
