"use client";

import { useMemo, useState } from "react";
import type { ValuationDistrict, ValuationReferenceData } from "@/lib/types";
import ValuationAnswer from "@/components/ValuationAnswer";
import ValuationDistrictExtras from "@/components/ValuationDistrictExtras";
import ValuationTable, { type ValuationView } from "@/components/ValuationTable";

const number = (value: number): string => Math.round(value).toLocaleString("en-US");

const FIELD = "w-full border border-line rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-gold";

const VIEWS: readonly { value: ValuationView; label: string }[] = [
  { value: "deals", label: "الصفقات المسجّلة (الهيئة)" },
  { value: "asking", label: "المعروض حاليًا (مرجعنا)" },
];

const hasAny = (figures: Record<string, unknown>): boolean => Object.keys(figures).length > 0;

/** The two references side by side: a calculator for one unit, and every district. */
export default function ValuationReference({ data }: { data: ValuationReferenceData }) {
  const [districtName, setDistrictName] = useState("");
  const [unitType, setUnitType] = useState(data.kinds[0]?.unit_type ?? "");
  const [areaText, setAreaText] = useState("");
  const [search, setSearch] = useState("");
  const [view, setView] = useState<ValuationView>(data.cities.length > 0 ? "deals" : "asking");

  const chosen = useMemo(
    () => data.districts.find((row) => row.district === districtName.trim()),
    [data.districts, districtName]
  );
  const shown = useMemo(() => {
    const wanted = search.trim();
    const rows = data.districts.filter((row) => hasAny(view === "deals" ? row.figures : row.asking));
    const found = wanted ? rows.filter((row) => row.district.includes(wanted)) : rows;
    // The Authority's order is by deals; the listings' own order is by how many there are.
    return view === "deals" ? found : [...found].sort((first, second) => second.listings - first.listings);
  }, [data.districts, search, view]);
  const names = useMemo(
    () => data.districts.map((row) => row.district).sort((first, second) => first.localeCompare(second, "ar")),
    [data.districts]
  );

  const city = data.cities.find((row) => row.city === (chosen?.city ?? data.cities[0]?.city));
  const area = Number(areaText) > 0 ? Number(areaText) : 0;

  const choose = (row: ValuationDistrict): void => {
    setDistrictName(row.district);
    document.getElementById("valuation-calculator")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="space-y-6">
      <section id="valuation-calculator" className="rounded-xl border border-line bg-white p-5 shadow-sm">
        <h3 className="font-bold text-navy">حساب قيمة مرجعية</h3>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <label className="text-sm text-slate-600">
            الحي
            <input
              list="valuation-districts"
              value={districtName}
              onChange={(event) => setDistrictName(event.target.value)}
              placeholder="اكتب اسم الحي"
              className={`mt-1 ${FIELD}`}
            />
            <datalist id="valuation-districts">
              {names.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
          </label>
          <label className="text-sm text-slate-600">
            نوع الوحدة
            <select value={unitType} onChange={(event) => setUnitType(event.target.value)} className={`mt-1 ${FIELD}`}>
              {data.kinds.map((kind) => (
                <option key={kind.unit_type} value={kind.unit_type}>
                  {kind.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm text-slate-600">
            المساحة (م²)
            <input
              type="number"
              min="1"
              inputMode="decimal"
              value={areaText}
              onChange={(event) => setAreaText(event.target.value)}
              placeholder="مثال: 300"
              className={`mt-1 ${FIELD}`}
            />
          </label>
        </div>
        <div className="mt-4">
          {chosen ? (
            <>
              <ValuationAnswer
                deals={chosen.figures[unitType]}
                asking={chosen.asking[unitType]}
                area={area}
                period={city?.period ?? null}
                previousPeriod={city?.previous_period ?? null}
                minDeals={data.min_deals}
                minListings={data.min_listings}
              />
              <ValuationDistrictExtras
                market={{ district: chosen.district, supply: chosen.supply ?? null, recent: chosen.recent ?? [] }}
              />
            </>
          ) : (
            <p className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600">
              {districtName.trim()
                ? "هذا الحي ليست له صفقات منشورة ولا إعلانات بيع معروضة."
                : "اختر الحي ونوع الوحدة ليظهر متوسط سعر المتر في المرجعين."}
            </p>
          )}
        </div>
      </section>

      <section className="rounded-xl border border-line bg-white shadow-sm">
        <div className="space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-bold text-navy">متوسط سعر المتر في الأحياء</h3>
            <div role="group" aria-label="المرجع المعروض في الجدول" className="flex flex-wrap gap-2">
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
                ? `${city?.period ?? "لم تُسحب أرقام الهيئة بعد"}، `
                : "إعلانات البيع المعروضة الآن، بعد استبعاد الأسعار البعيدة عن غيرها، "}
              <span dir="ltr">{number(shown.length)}</span> حي. تحت كل متوسط {view === "deals" ? "عدد صفقاته" : "عدد إعلاناته"}.
            </p>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="ابحث باسم الحي..."
              aria-label="ابحث باسم الحي"
              className={`max-w-xs ${FIELD}`}
            />
          </div>
        </div>
        <ValuationTable rows={shown} kinds={data.kinds} view={view} onChoose={choose} />
      </section>
    </div>
  );
}
