// How the matching engine reads a request's budget (listings/matcher.py): requests never say
// what their figure covers, so its size decides. The same limits here, so the row says what the
// engine will compare.
const PER_METRE_CEILING = 20_000;
const LOWEST_RENT_BUDGET = 500;
const MONTHLY_RENT_CEILING = 10_000;

const RENT_PURPOSES = ["للايجار", "ايجار"];
const SALE_PURPOSES = ["للبيع", "بيع", "شراء", "للشراء"];

interface Budget {
  purpose: string | null;
  price_display: string | null;
  min_price: number | string | null;
  max_price: number | string | null;
}

/** What the figure is taken to be, or "" for a budget that reads as a plain total. */
function budgetReading({ purpose, min_price, max_price }: Budget): string {
  const budget = Number(max_price || min_price || 0);
  if (!budget) return "";
  const kind = (purpose ?? "").replace(/[أإآ]/g, "ا").trim();
  if (RENT_PURPOSES.includes(kind)) {
    if (budget < LOWEST_RENT_BUDGET) return "مبلغ صغير لا يُقارن";
    return budget < MONTHLY_RENT_CEILING ? "إيجار شهري" : "إيجار سنوي";
  }
  if (SALE_PURPOSES.includes(kind) && budget < PER_METRE_CEILING) return "سعر المتر";
  return "";
}

/** A request's budget with what the figure covers: under it in a table cell, beside it with
 * `inline`. A request that names no budget is greyed. */
export default function EmployeeRequestBudget({ request, inline = false }: { request: Budget; inline?: boolean }) {
  const named = Boolean(Number(request.max_price || request.min_price || 0));
  const reading = budgetReading(request);
  if (!named) {
    return <span className="font-normal text-slate-500">{request.price_display || "بلا ميزانية"}</span>;
  }
  return (
    <>
      {request.price_display}
      {reading && (
        <span className={`text-xs font-normal text-slate-500 ${inline ? "ms-1" : "block"}`}>
          {inline ? `(${reading})` : reading}
        </span>
      )}
    </>
  );
}
