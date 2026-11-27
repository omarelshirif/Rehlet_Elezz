import type { CityMarket } from "@/lib/types";

const number = (value: number): string => Math.round(value).toLocaleString("en-US");
const decimal = (value: number): string => value.toLocaleString("en-US", { maximumFractionDigits: 2 });

/** How far a figure moved from the period before; nothing when the platform gives no change. */
function Change({ percent }: { percent: number | null }) {
  if (percent === null) return null;
  if (percent === 0) return <span className="text-xs text-slate-500">بلا تغيّر</span>;
  return (
    <span className={`text-xs ${percent > 0 ? "text-emerald-700" : "text-red-700"}`}>
      {percent > 0 ? "▲" : "▼"} <span dir="ltr">{decimal(Math.abs(percent))}%</span>
    </span>
  );
}

function Figure({ label, note, children }: { label: string; note?: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg bg-slate-50 px-4 py-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 flex flex-wrap items-baseline gap-2 font-bold text-navy">{children}</p>
      {note && <p className="mt-1 text-xs text-slate-500">{note}</p>}
    </div>
  );
}

/** The city as a whole, as the Authority's indicators platform has it: what a square metre
 *  sold for by kind of unit, and where rents are heading. */
export default function ValuationMarket({ market }: { market: CityMarket }) {
  const period = market.sale[0]?.period;
  return (
    <section className="mb-6 rounded-xl border border-line bg-white p-5 shadow-sm">
      <h2 className="font-bold text-navy">حالة السوق في {market.city}</h2>
      <p className="mt-1 text-sm text-slate-500">
        أرقام المدينة كلها كما تنشرها منصة المؤشرات العقارية، والسهم هو التغيّر عن الفترة السابقة.
      </p>

      {market.sale.length > 0 && (
        <>
          <h3 className="mt-4 text-sm font-bold text-slate-700">
            متوسط سعر المتر في صفقات البيع{period ? `، ${period}` : ""}
          </h3>
          <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {market.sale.map((kind) => (
              <Figure key={kind.label} label={kind.label} note={`${number(kind.deals)} صفقة`}>
                <span>
                  <span dir="ltr">{number(kind.average)}</span> ر.س
                </span>
                <Change percent={kind.change} />
              </Figure>
            ))}
          </div>
        </>
      )}

      {(market.rental_indices.length > 0 || market.rent_to_income || market.rental_increase) && (
        <>
          <h3 className="mt-4 text-sm font-bold text-slate-700">الإيجارات السكنية</h3>
          <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {market.rental_indices.map((index) => (
              <Figure key={index.label} label={`${index.label} (رقم قياسي)`} note={index.period}>
                <span dir="ltr">{decimal(index.value)}</span>
                <Change percent={index.change} />
              </Figure>
            ))}
            {market.rent_to_income && (
              <Figure label="نسبة الإيجار إلى الدخل" note={market.rent_to_income.period}>
                <span dir="ltr">{decimal(market.rent_to_income.value)}%</span>
                <Change percent={market.rent_to_income.change} />
              </Figure>
            )}
            {market.rental_increase && (
              <Figure label="معدل تغيّر أسعار الإيجارات السكنية" note={market.rental_increase.period}>
                <span dir="ltr">{decimal(market.rental_increase.value)}%</span>
              </Figure>
            )}
          </div>
        </>
      )}
    </section>
  );
}
