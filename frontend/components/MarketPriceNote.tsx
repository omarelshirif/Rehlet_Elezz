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

const AGAINST: Record<MarketPrice["basis"], string> = {
  deals: "متوسط صفقات الحي",
  contracts: "متوسط عقود الإيجار في الحي",
  listings: "متوسط الإيجار المعروض في الحي",
};

/** A listing beside its own kind in its district, for employees: a sale against the deals
 *  the Authority recorded, a rent against the Ejar network's contracts or, where those are
 *  too few, the platform's own listings for rent. The Authority is named beside its figures,
 *  as its approval asks. */
export default function MarketPriceNote({ market }: { market?: MarketPrice | null }) {
  if (!market) return null;
  return (
    <div className="text-xs font-normal text-slate-500">
      <span className={`inline-block rounded-full px-2 py-1 font-medium ${TONES[market.verdict]}`}>
        {verdictText(market, AGAINST[market.basis])}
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
        <>
          <p className="mt-1 leading-relaxed">
            الإيجار السنوي <span dir="ltr">{number(market.asking)}</span> ر.س، ومتوسط {market.kind} المعروضة للإيجار في حي{" "}
            {market.district} <span dir="ltr">{number(market.average)}</span> ر.س في{" "}
            <span dir="ltr">{number(market.deals)}</span> إعلان.
          </p>
          <p className="leading-relaxed">المصدر: إعلانات الإيجار المعروضة الآن على المنصة، وليست عقودًا موثقة.</p>
        </>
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
