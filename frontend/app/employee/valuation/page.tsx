import { employeeFetch } from "@/lib/api-server";
import type { ValuationReferenceData } from "@/lib/types";
import ValuationMarket from "@/components/ValuationMarket";
import ValuationSections from "@/components/ValuationSections";

export const dynamic = "force-dynamic";

function day(value: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toLocaleDateString("en-CA", { timeZone: "Asia/Riyadh" });
}

export default async function EmployeeValuationPage() {
  const data = await employeeFetch<ValuationReferenceData>("/employee/valuation/reference/");

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-navy">تقييم العقارات</h1>
        <p className="font-normal text-slate-500">مراجع تساعد على تقدير قيمة العقار أو إيجاره قبل عرضه أو التفاوض عليه.</p>
      </div>

      {data.market.map((market) => (
        <ValuationMarket key={market.city} market={market} />
      ))}

      <ValuationSections data={data} updated={day(data.updated_at)} rentUpdated={day(data.rent.updated_at)} />

      <p className="mt-6 text-xs leading-relaxed text-slate-500">
        مصدر الصفقات المسجّلة وعقود الإيجار الموثقة: منصة المؤشرات العقارية، الهيئة العامة للعقار. الأرقام في الصفحة مراجع استرشادية من
        متوسطات، وليست تقييمًا معتمدًا لعقار بعينه، ولا توصية بالبيع أو الشراء أو التأجير. للاستخدام الداخلي لموظفي
        المنصة فقط.
      </p>
    </div>
  );
}
