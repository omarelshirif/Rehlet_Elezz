"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import FilterMenu from "@/components/FilterMenu";
import { ChecklistPanel, DatePanel, RangePanel, type RangeChoice } from "@/components/FilterPanels";
import { Spinner } from "@/components/PendingMark";
import { formatDate } from "@/components/SourceDate";
import { hrefWith } from "@/lib/list-params";
import { MATCH_FILTERS, type MatchFilterValues } from "@/lib/match-filters";
import type { FilterOption, MatchFilterOptions } from "@/lib/types";

const SCORE_CHOICES: readonly RangeChoice[] = [
  { label: "90% فأكثر", min: 90 },
  { label: "80% فأكثر", min: 80 },
  { label: "70% فأكثر", min: 70 },
  { label: "أقل من 70%", max: 69 },
];

const COUNT_CHOICES: readonly RangeChoice[] = [
  { label: "1 إلى 5", min: 1, max: 5 },
  { label: "6 إلى 20", min: 6, max: 20 },
  { label: "21 إلى 100", min: 21, max: 100 },
  { label: "أكثر من 100", min: 101 },
];

const listOf = (value?: string) => (value ? value.split(",").filter(Boolean) : []);

function rangeText(min?: string, max?: string, unit = ""): string | undefined {
  if (min && max) return `${min}${unit}–${max}${unit}`;
  if (min) return `${min}${unit}+`;
  if (max) return `≤${max}${unit}`;
  return undefined;
}

interface Props {
  options: MatchFilterOptions;
  values: MatchFilterValues;
  /** Sort and page size, kept when the filters change. */
  keep: Record<string, string | undefined>;
}

export default function MatchFilters({ options, values, keep }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  const apply = (changes: MatchFilterValues) => {
    // Back to page 1: the old page number means different rows now.
    const href = pathname + hrefWith({ ...keep, ...values, ...changes, page: undefined });
    startTransition(() => router.push(href, { scroll: false }));
  };

  const checklist = (
    name: "type" | "category" | "city" | "district",
    label: string,
    choices: readonly FilterOption[],
    searchLabel?: string,
  ) => {
    const chosen = listOf(values[name]);
    return (
      <FilterMenu label={label} summary={chosen.length ? String(chosen.length) : undefined}>
        {(close) => (
          <ChecklistPanel
            options={choices}
            chosen={chosen}
            searchLabel={searchLabel}
            onApply={(picked) => {
              apply({ [name]: picked.join(",") || undefined });
              close();
            }}
          />
        )}
      </FilterMenu>
    );
  };

  const chips = [
    ...(["type", "category", "city", "district"] as const).flatMap((name) =>
      listOf(values[name]).map((value) => ({
        key: `${name}-${value}`,
        label: value,
        remove: () => apply({ [name]: listOf(values[name]).filter((v) => v !== value).join(",") || undefined }),
      })),
    ),
    ...(values.date_from || values.date_to
      ? [
          {
            key: "date",
            label: `التاريخ ${[values.date_from && `من ${formatDate(values.date_from)}`, values.date_to && `إلى ${formatDate(values.date_to)}`]
              .filter(Boolean)
              .join(" ")}`,
            remove: () => apply({ date_from: undefined, date_to: undefined }),
          },
        ]
      : []),
    ...(values.score_min || values.score_max
      ? [
          {
            key: "score",
            label: `التطابق ${rangeText(values.score_min, values.score_max, "%")}`,
            remove: () => apply({ score_min: undefined, score_max: undefined }),
          },
        ]
      : []),
    ...(values.count_min || values.count_max
      ? [
          {
            key: "count",
            label: `عدد التوافقات ${rangeText(values.count_min, values.count_max)}`,
            remove: () => apply({ count_min: undefined, count_max: undefined }),
          },
        ]
      : []),
  ];

  const clearAll = () => apply(Object.fromEntries(MATCH_FILTERS.map((name) => [name, undefined])));

  return (
    <section aria-label="فلاتر التوافقات" className="mb-5">
      <div className="flex flex-wrap items-center gap-2">
        {checklist("type", "نوع الطلب", options.types)}
        <FilterMenu label="التاريخ" summary={values.date_from || values.date_to ? "✓" : undefined}>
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
        {checklist("category", "التصنيف", options.categories, "ابحث عن تصنيف")}
        {checklist("city", "المدينة", options.cities)}
        {checklist("district", "الحي", options.districts, "ابحث عن حي")}
        <FilterMenu label="التطابق" summary={rangeText(values.score_min, values.score_max, "%")}>
          {(close) => (
            <RangePanel
              min={values.score_min}
              max={values.score_max}
              choices={SCORE_CHOICES}
              unit="%"
              onApply={(min, max) => {
                apply({ score_min: min || undefined, score_max: max || undefined });
                close();
              }}
            />
          )}
        </FilterMenu>
        <FilterMenu label="عدد التوافقات" summary={rangeText(values.count_min, values.count_max)}>
          {(close) => (
            <RangePanel
              min={values.count_min}
              max={values.count_max}
              choices={COUNT_CHOICES}
              onApply={(min, max) => {
                apply({ count_min: min || undefined, count_max: max || undefined });
                close();
              }}
            />
          )}
        </FilterMenu>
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
