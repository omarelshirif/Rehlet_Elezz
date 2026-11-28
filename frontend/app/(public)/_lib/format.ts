// How the visitor pages and their components write counts, areas and prices.

const NUMBER = new Intl.NumberFormat("en-US");
const PLURAL = new Intl.PluralRules("ar");

/** A noun in the forms Arabic gives it after a number. */
export interface CountedNoun {
  /** 1, written without the digit: "غرفة واحدة". */
  one: string;
  /** 2, written without the digit: "غرفتان". */
  two: string;
  /** 3 to 10: "غرف". */
  few: string;
  /** 11 to 99: "غرفة", and with its ending for a masculine noun: "عقارًا". */
  many: string;
  /** Whole hundreds and thousands: "غرفة", "عقار". */
  other: string;
}

export const ROOMS: CountedNoun = {
  one: "غرفة واحدة",
  two: "غرفتان",
  few: "غرف",
  many: "غرفة",
  other: "غرفة",
};

export const BATHROOMS: CountedNoun = {
  one: "دورة مياه واحدة",
  two: "دورتا مياه",
  few: "دورات مياه",
  many: "دورة مياه",
  other: "دورة مياه",
};

export const LIVING_ROOMS: CountedNoun = {
  one: "صالة واحدة",
  two: "صالتان",
  few: "صالات",
  many: "صالة",
  other: "صالة",
};

/** The adjective changes with the number as the noun does, so the two are kept together. */
export const AVAILABLE_LISTINGS: CountedNoun = {
  one: "عقار واحد متاح",
  two: "عقاران متاحان",
  few: "عقارات متاحة",
  many: "عقارًا متاحًا",
  other: "عقار متاح",
};

/** "غرفة واحدة", "غرفتان", "5 غرف", "12 غرفة": a count with its noun in the form that number takes. */
export function counted(count: number, noun: CountedNoun): string {
  const rule = PLURAL.select(count);
  if (rule === "one") return noun.one;
  if (rule === "two") return noun.two;
  // Nothing of something reads as its plural: "0 عقارات".
  const form = rule === "few" || rule === "zero" ? noun.few : rule === "many" ? noun.many : noun.other;
  return `${NUMBER.format(count)} ${form}`;
}

/** 377.70 reads better as 377.7, and 1250 as 1,250. */
export function formatArea(area: string | number): string {
  const value = Number(area);
  return Number.isFinite(value) ? NUMBER.format(Math.round(value * 100) / 100) : String(area);
}

export function formatNumber(value: number): string {
  return NUMBER.format(value);
}

// Some land is listed with its price per metre as its price. Dividing that by the area again
// gives a few riyals, far under what any metre in a Saudi city sells for.
const LOWEST_REAL_PRICE_PER_METRE = 100;

/** What a square metre of a listing for sale costs, or null when the listing can't tell. */
export function pricePerMetre(
  price: string | null | undefined,
  area: string | number | null | undefined,
  purpose: string | null | undefined,
): number | null {
  if (!price || area == null || !purpose?.includes("بيع")) return null;
  const total = Number(price.replace(/,/g, ""));
  const metres = Number(area);
  if (!Number.isFinite(total) || !Number.isFinite(metres) || metres <= 0) return null;
  const perMetre = Math.round(total / metres);
  return perMetre >= LOWEST_REAL_PRICE_PER_METRE ? perMetre : null;
}

/** The digits of what was typed, whichever keyboard typed them: "١٬٥٠٠" and "1,500" are both 1500. */
export function digitsOnly(text: string): string {
  return text
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x0660))
    .replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x06f0))
    .replace(/\D/g, "");
}

/** Digits as an amount is read: "1500000" is shown as "1,500,000". */
export function groupDigits(digits: string): string {
  return digits ? NUMBER.format(Number(digits)) : "";
}
