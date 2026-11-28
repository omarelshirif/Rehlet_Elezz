import type { MarketPrice } from "@/lib/types";

const number = (value: number): string => value.toLocaleString("en-US");

const TONES: Record<MarketPrice["verdict"], string> = {
  above: "bg-amber-50 text-amber-800",
  below: "bg-emerald-50 text-emerald-800",
  near: "bg-slate-100 text-slate-700",
};

function verdictText(market: MarketPrice, against: string): string {
  if (market.verdict === "near") return `قريب من ${against}`;
  return `${market.verdict === "above" ? "أعلى" : "أقل"} من ${against} بـ ${Math.abs(market.difference)}%`;
}

/** What the listing is set against, in the pill's words. An average of what is on offer is
 *  called that: asking prices are not deals, and must never read as the Authority's figures. */
function against(market: MarketPrice): string {
  if (market.basis === "deals") return "متوسط صفقات الحي";
  if (market.basis === "contracts") return "متوسط عقود الإيجار في الحي";
  return market.measure === "metre" ? "متوسط سعر المتر المعروض في الحي" : "متوسط الإيجار المعروض في الحي";
}

/** The platform's own listings as the yardstick, where the district has too few recorded
 *  deals (a sale, by the metre) or contracts (a rent, by the year) to compare with. */
function ListingsBasis({ market }: { market: MarketPrice }) {
  const sale = market.measure === "metre";
  return (
    <>
      <p className="mt-1 leading-relaxed">
        {sale ? "سعر المتر" : "الإيجار السنوي"} <span dir="ltr">{number(market.asking)}</span> ر.س، ومتوسط {market.kind}{" "}
        {sale ? "المعروضة للبيع" : "المعروضة للإيجار"} في حي {market.district}{" "}
        <span dir="ltr">{number(market.average)}</span> ر.س في <span dir="ltr">{number(market.deals)}</span> إعلان.
      </p>
      <p className="leading-relaxed">
        {sale
          ? "المصدر: إعلانات البيع المعروضة الآن على المنصة، وليست صفقات مسجلة."
          : "المصدر: إعلانات الإيجار المعروضة الآن على المنصة، وليست عقودًا موثقة."}
      </p>
    </>
  );
}

/** A listing beside its own kind in its district, for employees: a sale against the deals
 *  the Authority recorded, a rent against the Ejar network's contracts or, where either is
 *  too few, the platform's own listings. The Authority is named beside its figures, as its
 *  approval asks. */
export default function MarketPriceNote({ market }: { market?: MarketPrice | null }) {
  if (!market) return null;
  return (
    <div className="text-xs font-normal text-slate-500">
      <span className={`inline-block rounded-full px-2 py-1 font-medium ${TONES[market.verdict]}`}>
        {verdictText(market, against(market))}
      </span>
      {market.basis === "contracts" ? (
        <>
          <p className="mt-1 leading-relaxed">
            الإيجار السنوي <span dir="ltr">{number(market.asking)}</span> ر.س، ومتوسط {market.kind} في عقود حي {market.district}{" "}
            <span dir="ltr">{number(market.average)}</span> ر.س في <span dir="ltr">{number(market.deals)}</span> عقد خلال{" "}
            {market.period}.
          </p>
          <p className="leading-relaxed">المصدر: شبكة إيجار عبر منصة المؤشرات العقارية، الهيئة العامة للعقار.</p>
        </>
      ) : market.basis === "listings" ? (
        <ListingsBasis market={market} />
      ) : (
        <>
          <p className="mt-1 leading-relaxed">
            سعر المتر <span dir="ltr">{number(market.asking)}</span> ر.س، ومتوسط {market.kind} في حي {market.district}{" "}
            <span dir="ltr">{number(market.average)}</span> ر.س في <span dir="ltr">{number(market.deals)}</span> صفقة خلال{" "}
            {market.period}.
          </p>
          <p className="leading-relaxed">المصدر: منصة المؤشرات العقارية، الهيئة العامة للعقار.</p>
        </>
      )}
    </div>
  );
}
