import type { DistrictMarket } from "@/lib/types";

const number = (value: number): string => Math.round(value).toLocaleString("en-US");
const area = (value: number): string => value.toLocaleString("en-US", { maximumFractionDigits: 2 });

/** What was read by hand about one district from the Authority's services behind a login:
 *  the licensed adverts now up in it, and its newest recorded sale deals. */
export default function ValuationDistrictExtras({ market }: { market: DistrictMarket | null | undefined }) {
  if (!market) return null;
  const { supply, recent } = market;
  const district = { district: market.district };
  if (!supply && recent.length === 0) return null;
  return (
    <div className="mt-4 space-y-3">
      {supply && (
        <p className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-700">
          الإعلانات المرخّصة النشطة في حي {district.district} الآن: نحو{" "}
          <span dir="ltr" className="font-bold text-navy">
            {number(supply.ads)}
          </span>{" "}
          إعلان في السوق كله{supply.top ? `، وأكثرها ${supply.top}` : ""}.
        </p>
      )}
      {recent.length > 0 && (
        <div className="rounded-lg border border-line">
          <h4 className="px-4 pt-3 font-bold text-navy">آخر الصفقات المسجّلة في حي {district.district}</h4>
          <p className="px-4 pb-2 text-xs text-slate-500">الأحدث أولًا، بالأرقام المقرّبة كما تعرضها خدمة الصفقات.</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="table-head">
                  <th className="p-3">نوع الوحدة</th>
                  <th className="whitespace-nowrap p-3">المساحة (م²)</th>
                  <th className="whitespace-nowrap p-3">قيمة الصفقة (ر.س)</th>
                  <th className="whitespace-nowrap p-3">سعر المتر (ر.س)</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((deal, place) => (
                  // The list's own order is the deal's identity: the service gives no other.
                  <tr key={`${place}-${deal.unit_type}-${deal.value}-${deal.area}`} className="border-t border-line">
                    <td className="whitespace-nowrap p-3 text-slate-800">{deal.unit_type}</td>
                    <td className="p-3">
                      <span dir="ltr">{area(deal.area)}</span>
                    </td>
                    <td className="p-3 font-medium text-navy">
                      <span dir="ltr">{number(deal.value)}</span>
                    </td>
                    <td className="p-3">
                      <span dir="ltr">{number(deal.per_metre)}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <p className="text-xs text-slate-500">
        المصدر: خدمتا المعروض العقاري وصفقات بيع العقارات، منصة المؤشرات العقارية، الهيئة العامة للعقار. تُقرآن يدويًا
        بعد الدخول بالنفاذ ولا تتحدثان تلقائيًا.
      </p>
    </div>
  );
}
