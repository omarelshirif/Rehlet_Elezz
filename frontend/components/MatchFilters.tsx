"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import { CUSTOMER_IDENTITIES, identityLabel } from "@/components/CustomerIdentity";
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

// Whether anything was sent to the customer for the request, from any of the three lists.
const SENT_CHOICES = [
  { value: "yes", label: "تم الإرسال" },
  { value: "no", label: "لم يُرسل بعد" },
] as const;
const sentLabel = (value?: string) => SENT_CHOICES.find((choice) => choice.value === value)?.label;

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
  /** Requests our own listings fit; the button shows only on a list that has them. */
  oursCount?: number;
  /** The filters by match score and by number of matches; off on the plain list of requests. */
  matchNumbers?: boolean;
}

export default function MatchFilters({ options, values, keep, oursCount = 0, matchNumbers = true }: Props) {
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

  const identities = listOf(values.identity).filter((value) => identityLabel(value));
  const ownCount = options.own_requests ?? 0;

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
    ...identities.map((value) => ({
      key: `identity-${value}`,
      label: identityLabel(value) ?? "",
      remove: () => apply({ identity: identities.filter((v) => v !== value).join(",") || undefined }),
    })),
    ...(values.serious === "yes"
      ? [{ key: "serious", label: "طلبات جادة فقط", remove: () => apply({ serious: undefined }) }]
      : []),
    ...(values.ours === "yes"
      ? [{ key: "ours", label: "عقاراتنا فقط", remove: () => apply({ ours: undefined }) }]
      : []),
    ...(values.own === "yes"
      ? [{ key: "own", label: "طلباتنا فقط", remove: () => apply({ own: undefined }) }]
      : []),
    ...(sentLabel(values.sent)
      ? [{ key: "sent", label: sentLabel(values.sent) ?? "", remove: () => apply({ sent: undefined }) }]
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
    <section aria-label={matchNumbers ? "فلاتر التوافقات" : "تصنيفات الطلبات"} className="mb-5">
      <div className="flex flex-wrap items-center gap-2">
        {(oursCount > 0 || values.ours === "yes") && (
          <button
            type="button"
            aria-pressed={values.ours === "yes"}
            onClick={() => apply({ ours: values.ours === "yes" ? undefined : "yes" })}
            className={`flex items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium whitespace-nowrap transition ${
              values.ours === "yes"
                ? "border-gold bg-gold text-navy"
                : "border-gold/60 bg-gold/10 text-gold-deep hover:border-gold"
            }`}
          >
            عقاراتنا فقط ({oursCount})
          </button>
        )}
        {(ownCount > 0 || values.own === "yes") && (
          <button
            type="button"
            aria-pressed={values.own === "yes"}
            onClick={() => apply({ own: values.own === "yes" ? undefined : "yes" })}
            className={`flex items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium whitespace-nowrap transition ${
              values.own === "yes"
                ? "border-gold bg-gold text-navy"
                : "border-gold/60 bg-gold/10 text-gold-deep hover:border-gold"
            }`}
          >
            طلباتنا فقط ({ownCount})
          </button>
        )}
        {checklist("type", "نوع الطلب", options.types)}
        <button
          type="button"
          aria-pressed={values.serious === "yes"}
          onClick={() => apply({ serious: values.serious === "yes" ? undefined : "yes" })}
          className={`chip ${values.serious === "yes" ? "is-on" : ""}`}
        >
          طلبات جادة فقط
        </button>
        <FilterMenu label="هوية العميل" summary={identities.length ? String(identities.length) : undefined}>
          {(close) => (
            // The panel shows and returns the Arabic names; the address keeps the short values.
            <ChecklistPanel
              options={CUSTOMER_IDENTITIES.map((choice) => ({
                value: choice.label,
                count: options.identities?.find((option) => option.value === choice.value)?.count ?? 0,
              }))}
              chosen={identities.map((value) => identityLabel(value) ?? "")}
              onApply={(labels) => {
                const picked = CUSTOMER_IDENTITIES.filter((choice) => labels.includes(choice.label));
                apply({ identity: picked.map((choice) => choice.value).join(",") || undefined });
                close();
              }}
            />
          )}
        </FilterMenu>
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
        {matchNumbers && (
          <>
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
          </>
        )}
        <FilterMenu label="الإرسال للعميل" summary={sentLabel(values.sent)}>
          {(close) => (
            <div className="flex flex-col gap-1 p-2" role="radiogroup" aria-label="الإرسال للعميل">
              {[{ value: undefined, label: "الكل" }, ...SENT_CHOICES].map((choice) => {
                const selected = sentLabel(values.sent) ? values.sent === choice.value : !choice.value;
                return (
                  <button
                    key={choice.label}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    onClick={() => {
                      apply({ sent: choice.value });
                      close();
                    }}
                    className={`option ${selected ? "is-on" : ""}`}
                  >
                    {choice.label}
                  </button>
                );
              })}
            </div>
          )}
        </FilterMenu>
        {pending && <Spinner className="text-navy ms-1" />}
      </div>

      {chips.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {chips.map((chip) => (
            <span
              key={chip.key}
              className="badge badge-gold-soft gap-1 py-1 ps-3 pe-1"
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
