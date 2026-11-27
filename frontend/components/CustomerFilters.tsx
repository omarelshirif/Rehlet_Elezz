"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import { identityLabel } from "@/components/CustomerIdentity";
import FilterMenu from "@/components/FilterMenu";
import { ChecklistPanel, DatePanel, RangePanel, type RangeChoice } from "@/components/FilterPanels";
import { Spinner } from "@/components/PendingMark";
import { formatDate } from "@/components/SourceDate";
import { hrefWith } from "@/lib/list-params";
import { CUSTOMER_FILTERS, CUSTOMER_TYPE_LABELS, type CustomerFilterValues } from "@/lib/customer-filters";
import type { CustomerFilterChoices, FilterOption } from "@/lib/types";

const SOURCE_LABELS: Record<string, string> = { dealapp: "ديل أب", haraj: "حراج", direct: "عميل مباشر" };
const PHONE_LABELS: Record<string, string> = { yes: "له رقم", no: "بدون رقم" };

const COUNT_CHOICES: readonly RangeChoice[] = [
  { label: "بدون طلبات", max: 0 },
  { label: "طلب واحد", min: 1, max: 1 },
  { label: "2 إلى 5", min: 2, max: 5 },
  { label: "أكثر من 5", min: 6 },
];

const CHECKLISTS = ["identity", "source", "customer_type"] as const;
type Checklist = (typeof CHECKLISTS)[number];

const LABELS: Record<Checklist, (value: string) => string> = {
  identity: (value) => identityLabel(value) ?? "هوية غير معروفة",
  source: (value) => SOURCE_LABELS[value] ?? value,
  customer_type: (value) => CUSTOMER_TYPE_LABELS[value] ?? value,
};

const listOf = (value?: string) => (value ? value.split(",").filter(Boolean) : []);

function countText(min?: string, max?: string): string | undefined {
  if (min && max) return min === max ? min : `${min}–${max}`;
  if (min) return `${min}+`;
  if (max) return `≤${max}`;
  return undefined;
}

interface Props {
  options: CustomerFilterChoices;
  values: CustomerFilterValues;
  /** The search, kept when the filters change. */
  keep: Record<string, string | undefined>;
}

/** The filters above the list of customers, the same kind the smart matches list has. */
export default function CustomerFilters({ options, values, keep }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  const apply = (changes: CustomerFilterValues) => {
    // Back to page 1: the old page number means different rows now.
    const href = pathname + hrefWith({ ...keep, ...values, ...changes, page: undefined });
    startTransition(() => router.push(href, { scroll: false }));
  };

  // The panel shows and returns the Arabic names; the address keeps the short values.
  const checklist = (name: Checklist, label: string, choices: readonly FilterOption[]) => {
    const chosen = listOf(values[name]);
    const text = LABELS[name];
    return (
      <FilterMenu label={label} summary={chosen.length ? String(chosen.length) : undefined}>
        {(close) => (
          <ChecklistPanel
            options={choices.map((choice) => ({ value: text(choice.value), count: choice.count }))}
            chosen={chosen.map(text)}
            onApply={(labels) => {
              const picked = choices.filter((choice) => labels.includes(text(choice.value)));
              apply({ [name]: picked.map((choice) => choice.value).join(",") || undefined });
              close();
            }}
          />
        )}
      </FilterMenu>
    );
  };

  const phoneLabel = values.phone ? PHONE_LABELS[values.phone] : undefined;

  const chips = [
    ...CHECKLISTS.flatMap((name) =>
      listOf(values[name]).map((value) => ({
        key: `${name}-${value}`,
        label: LABELS[name](value),
        remove: () => apply({ [name]: listOf(values[name]).filter((v) => v !== value).join(",") || undefined }),
      })),
    ),
    ...(phoneLabel ? [{ key: "phone", label: phoneLabel, remove: () => apply({ phone: undefined }) }] : []),
    ...(values.count_min || values.count_max
      ? [
          {
            key: "count",
            label: `عدد الطلبات ${countText(values.count_min, values.count_max)}`,
            remove: () => apply({ count_min: undefined, count_max: undefined }),
          },
        ]
      : []),
    ...(values.date_from || values.date_to
      ? [
          {
            key: "date",
            label: `أُضيف ${[values.date_from && `من ${formatDate(values.date_from)}`, values.date_to && `إلى ${formatDate(values.date_to)}`]
              .filter(Boolean)
              .join(" ")}`,
            remove: () => apply({ date_from: undefined, date_to: undefined }),
          },
        ]
      : []),
  ];

  const clearAll = () => apply(Object.fromEntries(CUSTOMER_FILTERS.map((name) => [name, undefined])));

  return (
    <section aria-label="تصنيفات العملاء" className="mb-5">
      <div className="flex flex-wrap items-center gap-2">
        {checklist("identity", "هوية العميل", options.identities)}
        {checklist("source", "المصدر", options.sources)}
        {checklist("customer_type", "نوع العميل", options.customer_types)}
        <FilterMenu label="الجوال" summary={phoneLabel}>
          {(close) => (
            <div className="flex flex-col gap-1 p-2" role="radiogroup" aria-label="الجوال">
              {[{ value: undefined, label: "الكل", count: undefined }, ...options.phones.map((choice) => ({
                value: choice.value,
                label: PHONE_LABELS[choice.value] ?? choice.value,
                count: choice.count,
              }))].map((choice) => {
                const selected = phoneLabel ? values.phone === choice.value : !choice.value;
                return (
                  <button
                    key={choice.label}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    onClick={() => {
                      apply({ phone: choice.value });
                      close();
                    }}
                    className={`flex justify-between gap-6 rounded-lg px-3 py-2 text-right text-sm font-medium transition ${
                      selected ? "bg-navy text-white" : "text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    {choice.label}
                    {choice.count !== undefined && <span className="text-xs opacity-70">{choice.count}</span>}
                  </button>
                );
              })}
            </div>
          )}
        </FilterMenu>
        <FilterMenu label="عدد الطلبات" summary={countText(values.count_min, values.count_max)}>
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
        <FilterMenu label="تاريخ الإضافة" summary={values.date_from || values.date_to ? "✓" : undefined}>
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
