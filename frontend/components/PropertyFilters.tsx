"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import FilterMenu from "@/components/FilterMenu";
import { ChecklistPanel, ChoicePanel, DatePanel, RangePanel } from "@/components/FilterPanels";
import { Spinner } from "@/components/PendingMark";
import PropertyFilterChips from "@/components/PropertyFilterChips";
import TypeFilterPanel from "@/components/TypeFilterPanel";
import { queryOf } from "@/lib/list-params";
import {
  AREA_CHOICES,
  LEAST_CHOICES,
  PROPERTY_FILTERS,
  RENT_PERIOD_LABELS,
  dealOf,
  listOf,
  priceChoices,
  type PropertyFilterValues,
} from "@/lib/property-filters";
import type { FilterOption, PropertyFilterChoices } from "@/lib/types";

/** The filters that are a list of the values listings have, any number of them ticked. */
type Checklist = "purpose" | "property_type" | "city" | "district";
const LEAST = LEAST_CHOICES.map((value) => ({ value, label: `${value} فأكثر` }));
const RENT_PERIODS = Object.entries(RENT_PERIOD_LABELS).map(([value, label]) => ({ value, label }));
// The sources often call a rent yearly when the figure is a month's, so the list tells them
// apart by the amount. Until a period is chosen the two are mixed, and a range means little.
const MIXED_RENTS_HINT = "الأسعار كما كتبها المعلن، سنوية في الغالب وبعضها شهري. اختر «مدة الإيجار» لفصلها.";

interface Props {
  options: PropertyFilterChoices;
  values: PropertyFilterValues;
  /** Search, tab, sort and page size, kept when the filters change. */
  keep: Record<string, string | undefined>;
  /** Where on the page to land after a change, e.g. "#listings". */
  anchor?: string;
  /** Leaves out "مسح الكل", for a page that has its own link clearing these and its search together. */
  hideClear?: boolean;
}

/** The filters above a list of listings, the same kind the smart matches list has. */
export default function PropertyFilters({ options, values, keep, anchor = "", hideClear = false }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  const renting = dealOf(values.purpose) === "rent";

  const apply = (changes: PropertyFilterValues) => {
    const next = { ...values, ...changes };
    // A rent's period means nothing once the list is no longer of rents alone.
    if (dealOf(next.purpose) !== "rent") next.rent_period = undefined;
    // Back to page 1: the old page number means different rows now.
    const href = pathname + queryOf({ ...keep, ...next, page: undefined }) + anchor;
    startTransition(() => router.push(href, { scroll: false }));
  };

  const checklist = (
    name: Checklist,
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

  /** A filter that is one value or none: at least so many rooms, a rent's period. */
  const choice = (
    name: "min_rooms" | "min_bathrooms" | "rent_period",
    label: string,
    choices: readonly { value: string; label: string }[],
    summary: string | undefined,
  ) => (
    <FilterMenu label={label} summary={summary}>
      {(close) => (
        <ChoicePanel
          label={label}
          choices={choices}
          chosen={values[name]}
          onApply={(value) => {
            apply({ [name]: value });
            close();
          }}
        />
      )}
    </FilterMenu>
  );

  const kinds = options.categories;
  const chosenKinds = listOf(values.category);
  const chosenTypes = listOf(values.property_type);

  return (
    <section aria-label="تصنيفات العقارات" className="mb-5">
      <div className="flex flex-wrap items-center gap-2">
        {checklist("purpose", "الغرض", options.purposes)}
        {kinds ? (
          // The broad kinds first, the 68 types as listings spell them inside each.
          <FilterMenu
            label="نوع العقار"
            summary={chosenKinds.length + chosenTypes.length ? String(chosenKinds.length + chosenTypes.length) : undefined}
          >
            {(close) => (
              <TypeFilterPanel
                categories={kinds}
                chosenCategories={chosenKinds}
                chosenTypes={chosenTypes}
                onApply={(categories, types) => {
                  apply({ category: categories.join(",") || undefined, property_type: types.join(",") || undefined });
                  close();
                }}
              />
            )}
          </FilterMenu>
        ) : (
          checklist("property_type", "نوع العقار", options.types, "ابحث عن نوع")
        )}
        {options.cities.length > 1 && checklist("city", "المدينة", options.cities)}
        {checklist("district", "الحي", options.districts, "ابحث عن حي")}
        <FilterMenu label="السعر" summary={values.min_price || values.max_price ? "✓" : undefined}>
          {(close) => (
            <RangePanel
              min={values.min_price}
              max={values.max_price}
              choices={priceChoices(values.purpose, values.rent_period)}
              unit="ريال"
              hint={renting && !values.rent_period ? MIXED_RENTS_HINT : undefined}
              onApply={(min, max) => {
                apply({ min_price: min || undefined, max_price: max || undefined });
                close();
              }}
            />
          )}
        </FilterMenu>
        {renting &&
          choice("rent_period", "مدة الإيجار", RENT_PERIODS, values.rent_period && RENT_PERIOD_LABELS[values.rent_period])}
        <FilterMenu label="المساحة" summary={values.min_area || values.max_area ? "✓" : undefined}>
          {(close) => (
            <RangePanel
              min={values.min_area}
              max={values.max_area}
              choices={AREA_CHOICES}
              unit="م²"
              onApply={(min, max) => {
                apply({ min_area: min || undefined, max_area: max || undefined });
                close();
              }}
            />
          )}
        </FilterMenu>
        {choice("min_rooms", "الغرف", LEAST, values.min_rooms && `${values.min_rooms}+`)}
        {choice("min_bathrooms", "دورات المياه", LEAST, values.min_bathrooms && `${values.min_bathrooms}+`)}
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

      <PropertyFilterChips
        values={values}
        onChange={apply}
        onClearAll={
          hideClear ? undefined : () => apply(Object.fromEntries(PROPERTY_FILTERS.map((name) => [name, undefined])))
        }
      />
    </section>
  );
}
