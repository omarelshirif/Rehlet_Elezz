import { BATHROOMS, ROOMS, counted } from "@/app/(public)/_lib/format";
import { formatDate } from "@/components/SourceDate";
import { RENT_PERIOD_LABELS, listOf, type PropertyFilterValues } from "@/lib/property-filters";

const NUMBER = new Intl.NumberFormat("en-US");
// The filters that take several values: each value is a chip of its own.
const CHOICES = ["purpose", "category", "property_type", "city", "district"] as const;

interface Chip {
  key: string;
  label: string;
  /** What taking the chip off changes in the address. */
  without: PropertyFilterValues;
}

/** "500,000 – 900,000", or the one end that was given. */
export function rangeText(min?: string, max?: string): string | undefined {
  const [low, high] = [min, max].map((value) => (value ? NUMBER.format(Number(value)) : ""));
  if (low && high) return `${low} – ${high}`;
  if (low) return `من ${low}`;
  if (high) return `حتى ${high}`;
  return undefined;
}

/** "3 غرف فأكثر"; nothing for a value that isn't a count. */
function atLeast(value: string | undefined, noun: typeof ROOMS): string | null {
  const count = Number(value);
  return Number.isInteger(count) && count > 0 ? `${counted(count, noun)} فأكثر` : null;
}

function chipsOf(values: PropertyFilterValues): Chip[] {
  const chips: Chip[] = CHOICES.flatMap((name) =>
    listOf(values[name]).map((value) => ({
      key: `${name}-${value}`,
      label: value,
      without: { [name]: listOf(values[name]).filter((other) => other !== value).join(",") || undefined },
    })),
  );
  const add = (key: string, label: string | null | undefined, ...names: (keyof PropertyFilterValues)[]) => {
    if (label) chips.push({ key, label, without: Object.fromEntries(names.map((name) => [name, undefined])) });
  };

  const price = rangeText(values.min_price, values.max_price);
  add("price", price && `السعر ${price} ريال`, "min_price", "max_price");
  const period = values.rent_period && RENT_PERIOD_LABELS[values.rent_period];
  add("rent_period", period && `إيجار ${period}`, "rent_period");
  const area = rangeText(values.min_area, values.max_area);
  add("area", area && `المساحة ${area} م²`, "min_area", "max_area");
  add("rooms", atLeast(values.min_rooms, ROOMS), "min_rooms");
  add("bathrooms", atLeast(values.min_bathrooms, BATHROOMS), "min_bathrooms");
  const dates = [values.date_from && `من ${formatDate(values.date_from)}`, values.date_to && `إلى ${formatDate(values.date_to)}`]
    .filter(Boolean)
    .join(" ");
  add("date", dates && `تاريخ العرض ${dates}`, "date_from", "date_to");
  return chips;
}

/** What is narrowing the list, each as a chip that takes it off. */
export default function PropertyFilterChips({
  values,
  onChange,
  onClearAll,
}: {
  values: PropertyFilterValues;
  onChange: (changes: PropertyFilterValues) => void;
  /** Adds "مسح الكل"; left out by a page that has its own link clearing these with its search. */
  onClearAll?: () => void;
}) {
  const chips = chipsOf(values);
  if (chips.length === 0) return null;

  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {chips.map((chip) => (
        <span key={chip.key} className="badge badge-gold-soft gap-1 py-1 ps-3 pe-1">
          {chip.label}
          <button
            type="button"
            onClick={() => onChange(chip.without)}
            aria-label={`إزالة ${chip.label}`}
            className="flex size-5 items-center justify-center rounded-full hover:bg-gold/30"
          >
            <svg viewBox="0 0 10 10" aria-hidden className="size-2.5">
              <path d="M2 2l6 6M8 2 2 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
        </span>
      ))}
      {onClearAll && (
        <button type="button" onClick={onClearAll} className="text-xs font-bold text-slate-500 underline hover:text-navy">
          مسح الكل
        </button>
      )}
    </div>
  );
}
