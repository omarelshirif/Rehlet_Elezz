"use client";

import { useMemo, useState } from "react";
import type { AskingFigure, ValuationDistrict, ValuationFigure, ValuationReferenceData } from "@/lib/types";
import ValuationTable, { type ValuationView } from "@/components/ValuationTable";

const number = (value: number): string => Math.round(value).toLocaleString("en-US");

const FIELD = "w-full border border-line rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-gold";

const VIEWS: readonly { value: ValuationView; label: string }[] = [
  { value: "deals", label: "العقود الموثقة (شبكة إيجار)" },
  { value: "asking", label: "المعروض حاليًا (مرجعنا)" },
];

const hasAny = (figures: Record<string, unknown>): boolean => Object.keys(figures).length > 0;

function Line({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-t border-line py-2 first:border-t-0">
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="font-bold text-navy">{children}</dd>
    </div>
  );
}

interface CardProps {
  title: string;
  source: string;
  /** What the average is counted over, in words: "عقد", "إعلان". */
  counted: string;
  average: number | undefined;
  count: number | undefined;
  enough: boolean | undefined;
  least: number;
  none: string;
}

/** One reference's answer for a kind of home in a district: a year's rent and what it rests on. */
function Card({ title, source, counted, average, count, enough, least, none }: CardProps) {
  return (
    <div className="rounded-lg border border-line p-4">
      <h4 className="font-bold text-navy">{title}</h4>
      <p className="mb-2 text-xs text-slate-500">{source}</p>
      {average === undefined || count === undefined ? (
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">{none}</p>
      ) : (
        <>
          <dl>
            <Line label="متوسط الإيجار السنوي">
              <span dir="ltr">{number(average)}</span> ر.س
            </Line>
            <Line label="يعادل شهريًا">
              <span dir="ltr">{number(average / 12)}</span> ر.س
            </Line>
            <Line label="المحسوب">
              <span dir="ltr">{number(count)}</span> {counted}
            </Line>
          </dl>
          {!enough && (
            <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
              أقل من <span dir="ltr">{least}</span> {counted}، فالمتوسط ضعيف الدلالة.
            </p>
          )}
        </>
      )}
    </div>
  );
}

interface AnswerProps {
  contracts: ValuationFigure | undefined;
  asking: AskingFigure | undefined;
  period: string | null;
  minDeals: number;
  minListings: number;
}

function Answer({ contracts, asking, period, minDeals, minListings }: AnswerProps) {
  const gap = contracts && asking ? Math.round((asking.average / contracts.average - 1) * 100) : null;
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-2">
        <Card
          title="العقود الموثقة"
          source={`مرجع الهيئة العامة للعقار، شبكة إيجار${period ? `، ${period}` : ""}`}
          counted="عقد"
          average={contracts?.average}
          count={contracts?.deals}
          enough={contracts?.enough}
          least={minDeals}
          none={period ? "لا توجد عقود منشورة لهذا النوع في هذا الحي." : "لم تُقرأ أرقام شبكة إيجار بعد."}
        />
        <Card
          title="المعروض حاليًا"
          source="مرجعنا: إعلانات الإيجار المعروضة الآن على المنصة"
          counted="إعلان"
          average={asking?.average}
          count={asking?.listings}
          enough={asking?.enough}
          least={minListings}
          none="لا توجد إعلانات إيجار معروضة الآن لهذا النوع في هذا الحي بسعر واضح."
        />
      </div>
      {gap !== null && (
        <p className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-700">
          {gap === 0 ? (
            "المعروض يساوي متوسط العقود الموثقة."
          ) : (
            <>
              المعروض {gap > 0 ? "أعلى من" : "أقل من"} متوسط العقود الموثقة بـ{" "}
              <span dir="ltr" className="font-bold">
                {Math.abs(gap)}%
              </span>
              .
            </>
          )}
        </p>
      )}
    </div>
  );
}

/** What homes rent for a year, district by district: the Ejar network's contracts beside the
 *  platform's own listings. */
export default function ValuationRent({ data }: { data: ValuationReferenceData }) {
  const { kinds, districts, period } = data.rent;
  const [districtName, setDistrictName] = useState("");
  const [unitType, setUnitType] = useState(kinds[0]?.unit_type ?? "");
  const [search, setSearch] = useState("");
  const [view, setView] = useState<ValuationView>(period ? "deals" : "asking");

  const chosen = useMemo(() => districts.find((row) => row.district === districtName.trim()), [districts, districtName]);
  const shown = useMemo(() => {
    const wanted = search.trim();
    const rows = districts.filter((row) => hasAny(view === "deals" ? row.figures : row.asking));
    const found = wanted ? rows.filter((row) => row.district.includes(wanted)) : rows;
    // The contracts' order is by contracts; the listings' own order is by how many there are.
    return view === "deals" ? found : [...found].sort((first, second) => second.listings - first.listings);
  }, [districts, search, view]);
  const names = useMemo(
    () => districts.map((row) => row.district).sort((first, second) => first.localeCompare(second, "ar")),
    [districts]
  );

  const choose = (row: ValuationDistrict): void => {
    setDistrictName(row.district);
    document.getElementById("valuation-rent-calculator")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="space-y-6">
      <section id="valuation-rent-calculator" className="rounded-xl border border-line bg-white p-5 shadow-sm">
        <h3 className="font-bold text-navy">إيجار مرجعي لوحدة</h3>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <label className="text-sm text-slate-600">
            الحي
            <input
              list="valuation-rent-districts"
              value={districtName}
              onChange={(event) => setDistrictName(event.target.value)}
              placeholder="اكتب اسم الحي"
              className={`mt-1 ${FIELD}`}
            />
            <datalist id="valuation-rent-districts">
              {names.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
          </label>
          <label className="text-sm text-slate-600">
            نوع الوحدة
            <select value={unitType} onChange={(event) => setUnitType(event.target.value)} className={`mt-1 ${FIELD}`}>
              {kinds.map((kind) => (
                <option key={kind.unit_type} value={kind.unit_type}>
                  {kind.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="mt-4">
          {chosen ? (
            <Answer
              contracts={chosen.figures[unitType]}
              asking={chosen.asking[unitType]}
              period={period}
              minDeals={data.min_deals}
              minListings={data.min_listings}
            />
          ) : (
            <p className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600">
              {districtName.trim()
                ? "هذا الحي ليست له عقود منشورة ولا إعلانات إيجار معروضة."
                : "اختر الحي ونوع الوحدة ليظهر متوسط الإيجار في المرجعين."}
            </p>
          )}
        </div>
      </section>

      <section className="rounded-xl border border-line bg-white shadow-sm">
        <div className="space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-bold text-navy">متوسط الإيجار السنوي في الأحياء</h3>
            <div role="group" aria-label="المرجع المعروض في جدول الإيجار" className="flex flex-wrap gap-2">
              {VIEWS.map((choice) => (
                <button
                  key={choice.value}
                  type="button"
                  aria-pressed={view === choice.value}
                  onClick={() => setView(choice.value)}
                  className={`rounded-lg px-3 py-2 text-sm font-medium transition ${
                    view === choice.value ? "bg-navy text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {choice.label}
                </button>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-500">
              {view === "deals"
                ? `${period ?? "لم تُقرأ أرقام شبكة إيجار بعد"}، `
                : "إعلانات الإيجار المعروضة الآن، بعد استبعاد الأسعار البعيدة عن غيرها، "}
              <span dir="ltr">{number(shown.length)}</span> حي. تحت كل متوسط {view === "deals" ? "عدد عقوده" : "عدد إعلاناته"}.
            </p>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="ابحث باسم الحي..."
              aria-label="ابحث باسم الحي في الإيجار"
              className={`max-w-xs ${FIELD}`}
            />
          </div>
        </div>
        <ValuationTable rows={shown} kinds={kinds} view={view} onChoose={choose} counted={view === "deals" ? "عقد" : "إعلان"} />
      </section>
    </div>
  );
}
