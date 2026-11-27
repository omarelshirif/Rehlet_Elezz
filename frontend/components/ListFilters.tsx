"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import FilterMenu from "@/components/FilterMenu";
import { ChecklistPanel, DatePanel } from "@/components/FilterPanels";
import { Spinner } from "@/components/PendingMark";
import { formatDate } from "@/components/SourceDate";
import { hrefWith } from "@/lib/list-params";
import type { FilterOption } from "@/lib/types";

export interface ListFilterMenu {
  /** The filter's ?name= in the address. */
  name: string;
  label: string;
  /** A value may carry the text to show in place of itself. */
  options: readonly (FilterOption & { label?: string })[];
  searchLabel?: string;
}

interface Props {
  ariaLabel: string;
  menus: readonly ListFilterMenu[];
  /** Adds a from/to date filter (?date_from= and ?date_to=) under this name. */
  dateLabel?: string;
  values: Record<string, string | undefined>;
}

const listOf = (value?: string) => (value ? value.split(",").filter(Boolean) : []);

export default function ListFilters({ ariaLabel, menus, dateLabel, values }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  const apply = (changes: Record<string, string | undefined>) => {
    // Back to page 1: the old page number means different rows now.
    const href = pathname + hrefWith({ ...values, ...changes, page: undefined });
    startTransition(() => router.push(href, { scroll: false }));
  };

  const chips = [
    ...menus.flatMap((menu) => {
      const text = (value: string) => menu.options.find((option) => option.value === value)?.label ?? value;
      return listOf(values[menu.name]).map((value) => ({
        key: `${menu.name}-${value}`,
        label: text(value),
        remove: () =>
          apply({ [menu.name]: listOf(values[menu.name]).filter((v) => v !== value).join(",") || undefined }),
      }));
    }),
    ...(dateLabel && (values.date_from || values.date_to)
      ? [
          {
            key: "date",
            label: `${dateLabel} ${[values.date_from && `من ${formatDate(values.date_from)}`, values.date_to && `إلى ${formatDate(values.date_to)}`]
              .filter(Boolean)
              .join(" ")}`,
            remove: () => apply({ date_from: undefined, date_to: undefined }),
          },
        ]
      : []),
  ];

  const clearAll = () =>
    apply(Object.fromEntries([...menus.map((menu) => menu.name), "date_from", "date_to"].map((name) => [name, undefined])));

  return (
    <section aria-label={ariaLabel} className="mb-5">
      <div className="flex flex-wrap items-center gap-2">
        {menus.map((menu) => {
          const chosen = listOf(values[menu.name]);
          // The panel shows and returns the shown text; the address keeps the values.
          const text = (option: FilterOption & { label?: string }) => option.label ?? option.value;
          return (
            <FilterMenu key={menu.name} label={menu.label} summary={chosen.length ? String(chosen.length) : undefined}>
              {(close) => (
                <ChecklistPanel
                  options={menu.options.map((option) => ({ value: text(option), count: option.count }))}
                  chosen={menu.options.filter((option) => chosen.includes(option.value)).map(text)}
                  searchLabel={menu.searchLabel}
                  onApply={(labels) => {
                    const picked = menu.options.filter((option) => labels.includes(text(option)));
                    apply({ [menu.name]: picked.map((option) => option.value).join(",") || undefined });
                    close();
                  }}
                />
              )}
            </FilterMenu>
          );
        })}
        {dateLabel && (
          <FilterMenu label={dateLabel} summary={values.date_from || values.date_to ? "✓" : undefined}>
            {(close) => (
              <DatePanel
                from={values.date_from}
                to={values.date_to}
                onApply={(from, to) => {
                  apply({ date_from: from || undefined, date_to: to || undefined });
                  close();
                }}
              />
            )}
          </FilterMenu>
        )}
        {pending && <Spinner className="text-navy ms-1" />}
      </div>

      {chips.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {chips.map((chip) => (
            <span
              key={chip.key}
              className="flex items-center gap-1 rounded-full bg-gold/15 py-1 ps-3 pe-1 text-xs font-medium text-gold-deep"
            >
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
          <button type="button" onClick={clearAll} className="text-xs font-bold text-slate-500 underline hover:text-navy">
            مسح الكل
          </button>
        </div>
      )}
    </section>
  );
}
