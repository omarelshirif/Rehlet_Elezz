"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import FilterMenu from "@/components/FilterMenu";
import { ChecklistPanel, DatePanel, RangePanel, type RangeChoice } from "@/components/FilterPanels";
import { Spinner } from "@/components/PendingMark";
import { formatDate } from "@/components/SourceDate";
import { hrefWith } from "@/lib/list-params";
import { PROPERTY_FILTERS, type PropertyFilterValues } from "@/lib/property-filters";
import type { FilterOption, PropertyFilterChoices } from "@/lib/types";

const PRICE_CHOICES: readonly RangeChoice[] = [
  { label: "حتى 50 ألف", max: 50000 },
  { label: "50 – 100 ألف", min: 50000, max: 100000 },
  { label: "100 – 500 ألف", min: 100000, max: 500000 },
  { label: "500 ألف – مليون", min: 500000, max: 1000000 },
  { label: "مليون – 3 مليون", min: 1000000, max: 3000000 },
  { label: "أكثر من 3 مليون", min: 3000000 },
];

const NUMBER = new Intl.NumberFormat("en-US");
const CHECKLISTS = ["purpose", "property_type", "city", "district"] as const;

const listOf = (value?: string) => (value ? value.split(",").filter(Boolean) : []);

function priceText(min?: string, max?: string): string | undefined {
  const [low, high] = [min, max].map((value) => (value ? NUMBER.format(Number(value)) : ""));
  if (low && high) return `${low} – ${high}`;
  if (low) return `من ${low}`;
  if (high) return `حتى ${high}`;
  return undefined;
}

interface Props {
  options: PropertyFilterChoices;
  values: PropertyFilterValues;
  /** Search, tab, sort and page size, kept when the filters change. */
  keep: Record<string, string | undefined>;
  /** Where on the page to land after a change, e.g. "#listings". */
  anchor?: string;
}

/** The filters above a list of listings, the same kind the smart matches list has. */
export default function PropertyFilters({ options, values, keep, anchor = "" }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  const apply = (changes: PropertyFilterValues) => {
    // Back to page 1: the old page number means different rows now.
    const href = pathname + hrefWith({ ...keep, ...values, ...changes, page: undefined }) + anchor;
    startTransition(() => router.push(href, { scroll: false }));
  };

  const checklist = (
    name: (typeof CHECKLISTS)[number],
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
    ...CHECKLISTS.flatMap((name) =>
      listOf(values[name]).map((value) => ({
        key: `${name}-${value}`,
        label: value,
        remove: () => apply({ [name]: listOf(values[name]).filter((v) => v !== value).join(",") || undefined }),
      })),
    ),
    ...(values.min_price || values.max_price
      ? [
          {
            key: "price",
            label: `السعر ${priceText(values.min_price, values.max_price)}`,
            remove: () => apply({ min_price: undefined, max_price: undefined }),
          },
        ]
      : []),
    ...(values.date_from || values.date_to
      ? [
          {
            key: "date",
            label: `تاريخ العرض ${[values.date_from && `من ${formatDate(values.date_from)}`, values.date_to && `إلى ${formatDate(values.date_to)}`]
              .filter(Boolean)
              .join(" ")}`,
            remove: () => apply({ date_from: undefined, date_to: undefined }),
          },
        ]
      : []),
  ];

  const clearAll = () => apply(Object.fromEntries(PROPERTY_FILTERS.map((name) => [name, undefined])));

  return (
    <section aria-label="تصنيفات العقارات" className="mb-5">
      <div className="flex flex-wrap items-center gap-2">
        {checklist("purpose", "الغرض", options.purposes)}
        {checklist("property_type", "نوع العقار", options.types, "ابحث عن نوع")}
        {options.cities.length > 1 && checklist("city", "المدينة", options.cities)}
        {checklist("district", "الحي", options.districts, "ابحث عن حي")}
        <FilterMenu label="السعر" summary={values.min_price || values.max_price ? "✓" : undefined}>
          {(close) => (
            <RangePanel
              min={values.min_price}
              max={values.max_price}
              choices={PRICE_CHOICES}
              onApply={(min, max) => {
                apply({ min_price: min || undefined, max_price: max || undefined });
                close();
              }}
            />
          )}
        </FilterMenu>
        <FilterMenu label="تاريخ العرض" summary={values.date_from || values.date_to ? "✓" : undefined}>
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
