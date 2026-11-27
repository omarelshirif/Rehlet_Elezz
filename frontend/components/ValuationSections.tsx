"use client";

import { useState } from "react";
import type { ValuationReferenceData } from "@/lib/types";
import ValuationReference from "@/components/ValuationReference";
import ValuationRent from "@/components/ValuationRent";

type Purpose = "sale" | "rent";

const PURPOSES: readonly { value: Purpose; label: string }[] = [
  { value: "sale", label: "تقييم البيع" },
  { value: "rent", label: "تقييم الإيجار" },
];

function Reference({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-white p-4">
      <h2 className="font-bold text-navy">{title}</h2>
      <p className="mt-1 text-sm leading-relaxed text-slate-600">{children}</p>
    </div>
  );
}

/** The valuation page's two halves, sale and rent, one shown at a time. */
export default function ValuationSections({
  data,
  updated,
  rentUpdated,
}: {
  data: ValuationReferenceData;
  /** The day the sale figures were last pulled, and the day the rent contracts were last read. */
  updated: string | null;
  rentUpdated: string | null;
}) {
  const [purpose, setPurpose] = useState<Purpose>("sale");
  return (
    <div>
      <div role="group" aria-label="نوع التقييم" className="mb-6 flex flex-wrap gap-2">
        {PURPOSES.map((choice) => (
          <button
            key={choice.value}
            type="button"
            aria-pressed={purpose === choice.value}
            onClick={() => setPurpose(choice.value)}
            className={`rounded-lg px-5 py-2 font-bold transition ${
              purpose === choice.value ? "bg-navy text-white" : "bg-white text-slate-700 border border-line hover:bg-slate-50"
            }`}
          >
            {choice.label}
          </button>
        ))}
      </div>

      {purpose === "sale" ? (
        <>
          <div className="mb-6 grid gap-3 md:grid-cols-2">
            <Reference title="مرجع الهيئة العامة للعقار">
              متوسط سعر المتر في صفقات البيع المسجّلة لكل حي ونوع وحدة، كما تنشره منصة المؤشرات العقارية.
              {updated && (
                <>
                  {" "}
                  آخر سحب: <span dir="ltr">{updated}</span>.
                </>
              )}
            </Reference>
            <Reference title="مرجعنا: متوسط أسعار المعروض">
              متوسط سعر المتر المطلوب في إعلانات البيع المعروضة الآن على المنصة من كل المصادر، بعد استبعاد الأسعار
              البعيدة عن غيرها. العقار المعلن في أكثر من مصدر يُحسب أكثر من مرة.
            </Reference>
          </div>
          <ValuationReference data={data} />
        </>
      ) : (
        <>
          <div className="mb-6 grid gap-3 md:grid-cols-2">
            <Reference title="مرجع الهيئة العامة للعقار (شبكة إيجار)">
              {data.rent.period ? (
                <>
                  متوسط الإيجار السنوي وعدد العقود الموثقة في شبكة إيجار لكل حي ونوع وحدة، من خدمة المؤشر التفصيلي،
                  خلال {data.rent.period}. الخدمة تتطلب الدخول بالنفاذ، فتُقرأ يدويًا ولا تتحدث تلقائيًا.
                  {rentUpdated && (
                    <>
                      {" "}
                      آخر قراءة: <span dir="ltr">{rentUpdated}</span>.
                    </>
                  )}
                </>
              ) : (
                "لم تُقرأ بعد. خدمة المؤشر التفصيلي تتطلب الدخول بالنفاذ، فتُقرأ يدويًا."
              )}
            </Reference>
            <Reference title="مرجعنا: متوسط الإيجار المعروض">
              متوسط الإيجار السنوي المطلوب في إعلانات الإيجار المعروضة الآن على المنصة، لكل حي ونوع وحدة، بعد استبعاد
              الأسعار البعيدة عن غيرها. الإيجار الشهري يُحسب سنويًا، والإيجار اليومي لا يدخل. الأرقام من إعلانات
              معروضة وليست من عقود موثقة.
            </Reference>
          </div>
          <ValuationRent data={data} />
        </>
      )}
    </div>
  );
}
