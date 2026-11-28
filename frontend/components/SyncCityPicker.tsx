"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { searchKey, type SyncCitiesResponse, type SyncCity } from "@/lib/sync";

interface Props {
  /** Called after the choice is saved, so the panel shows the new cities. */
  onSaved: () => void;
}

type SaveState =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved" }
  | { kind: "error"; message: string };

function isCitiesResponse(value: unknown): value is SyncCitiesResponse {
  return (
    typeof value === "object" && value !== null && "cities" in value && Array.isArray(value.cities)
  );
}

function errorDetail(value: unknown): string {
  if (typeof value === "object" && value !== null && "detail" in value && typeof value.detail === "string") {
    return value.detail;
  }
  return "تعذر حفظ المدن، حاول مرة أخرى";
}

function SourceTags({ city }: { city: SyncCity }) {
  return (
    <span className="flex gap-1 text-[11px] font-medium">
      {city.dealapp && <span className="rounded bg-navy/5 px-1.5 py-0.5 text-navy">ديل أب</span>}
      {city.aqar && <span className="rounded bg-gold/15 px-1.5 py-0.5 text-gold-deep">عقار</span>}
    </span>
  );
}

export default function SyncCityPicker({ onSaved }: Props) {
  const [catalog, setCatalog] = useState<SyncCitiesResponse | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [draft, setDraft] = useState<readonly number[]>([]);
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");
  const [save, setSave] = useState<SaveState>({ kind: "idle" });

  const adopt = useCallback((data: SyncCitiesResponse) => {
    setCatalog(data);
    setDraft(data.cities.filter((city) => city.is_selected).map((city) => city.id));
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/employee/sync/cities")
      .then(async (res) => {
        const data: unknown = await res.json();
        if (cancelled) return;
        if (res.ok && isCitiesResponse(data)) adopt(data);
        else setLoadFailed(true);
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [adopt]);

  const cities = useMemo(() => catalog?.cities ?? [], [catalog]);
  const savedIds = useMemo(() => cities.filter((city) => city.is_selected).map((city) => city.id), [cities]);
  const chosen = useMemo(() => cities.filter((city) => draft.includes(city.id)), [cities, draft]);
  const added = chosen.filter((city) => !savedIds.includes(city.id));
  const removed = cities.filter((city) => savedIds.includes(city.id) && !draft.includes(city.id));
  const dirty = added.length > 0 || removed.length > 0;
  const max = catalog?.max_selected ?? 1;
  const full = draft.length >= max;

  const options = useMemo(() => {
    const wanted = searchKey(query);
    return cities.filter((city) => !draft.includes(city.id) && searchKey(city.name).includes(wanted));
  }, [cities, draft, query]);

  const add = (id: number) => {
    setDraft((current) => [...current, id]);
    setSave({ kind: "idle" });
    setQuery("");
  };

  const remove = (id: number) => {
    setDraft((current) => current.filter((chosenId) => chosenId !== id));
    setSave({ kind: "idle" });
  };

  const reset = () => {
    setDraft(savedIds);
    setAdding(false);
    setSave({ kind: "idle" });
  };

  const saveChoice = async () => {
    setSave({ kind: "saving" });
    try {
      const res = await fetch("/api/employee/sync/cities", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ selected: draft }),
      });
      const data: unknown = await res.json().catch(() => null);
      if (!res.ok || !isCitiesResponse(data)) {
        setSave({ kind: "error", message: errorDetail(data) });
        return;
      }
      adopt(data);
      setAdding(false);
      setSave({ kind: "saved" });
      onSaved();
    } catch {
      setSave({ kind: "error", message: "تعذر الاتصال بالخادم، حاول مرة أخرى" });
    }
  };

  if (loadFailed) {
    return (
      <p className="card p-4 text-sm text-red-600">
        تعذر تحميل قائمة المدن. حدّث الصفحة للمحاولة مرة أخرى.
      </p>
    );
  }

  return (
    <section className="card p-4" aria-label="مدن السحب">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="ms-1 me-2 text-sm font-bold text-navy">مدن السحب</h3>

        {!catalog && <span className="text-sm text-slate-500">جارِ تحميل المدن...</span>}

        {chosen.map((city) => (
          <span
            key={city.id}
            className={`chip py-1 ps-3 pe-1 ${savedIds.includes(city.id) ? "is-on" : ""}`}
          >
            {city.name}
            {!(city.dealapp && city.aqar) && (
              <span className="text-xs font-normal opacity-70">{city.dealapp ? "ديل أب فقط" : "عقار فقط"}</span>
            )}
            <button
              type="button"
              onClick={() => remove(city.id)}
              disabled={draft.length === 1}
              aria-label={`إزالة ${city.name}`}
              title={draft.length === 1 ? "يجب أن تبقى مدينة واحدة على الأقل" : `إزالة ${city.name}`}
              className="grid h-6 w-6 place-items-center rounded-full text-base leading-none hover:bg-white/20 disabled:cursor-not-allowed disabled:opacity-30"
            >
              ×
            </button>
          </span>
        ))}

        {catalog && (
          <button
            type="button"
            onClick={() => setAdding((open) => !open)}
            aria-expanded={adding}
            disabled={full && !adding}
            title={full ? `أقصى عدد ${max} مدن` : undefined}
            className="rounded-full border border-line px-3 py-1 text-sm font-medium text-navy transition hover:border-navy disabled:cursor-not-allowed disabled:opacity-40"
          >
            {adding ? "إغلاق القائمة" : "+ إضافة مدينة"}
          </button>
        )}

        {dirty && (
          <span className="ms-auto flex gap-2">
            <button
              type="button"
              onClick={reset}
              disabled={save.kind === "saving"}
              className="rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100"
            >
              تراجع
            </button>
            <button
              type="button"
              onClick={saveChoice}
              disabled={save.kind === "saving"}
              className="btn btn-accent px-4 py-1.5 text-sm hover:opacity-90"
            >
              {save.kind === "saving" ? "جارِ الحفظ..." : "حفظ المدن"}
            </button>
          </span>
        )}
      </div>

      {adding && (
        <div className="mt-3 border-t border-line pt-3">
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={`ابحث في ${cities.length} مدينة`}
            aria-label="ابحث عن مدينة"
            autoFocus
            className="field w-full text-sm sm:max-w-xs"
          />
          {full ? (
            <p className="mt-3 text-sm text-slate-500">
              بلغت أقصى عدد ({max} مدن). أزل مدينة لتضيف غيرها.
            </p>
          ) : (
            <ul className="mt-3 grid max-h-56 grid-cols-1 gap-1 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3">
              {options.map((city) => (
                <li key={city.id}>
                  <button
                    type="button"
                    onClick={() => add(city.id)}
                    className="flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-start text-sm text-navy hover:bg-slate-100"
                  >
                    {city.name}
                    <SourceTags city={city} />
                  </button>
                </li>
              ))}
              {options.length === 0 && <li className="px-3 py-2 text-sm text-slate-500">لا توجد مدينة بهذا الاسم</li>}
            </ul>
          )}
        </div>
      )}

      {dirty && (
        <ul className="mt-3 space-y-1 rounded-lg bg-gold/10 p-3 text-sm leading-relaxed text-navy">
          {added.length > 0 && (
            <>
              <li>
                أول سحب لـ{added.map((city) => city.name).join(" و")} يعود 30 يومًا إلى الوراء، فيأخذ وقتًا أطول
                من المعتاد.
              </li>
              <li>
                كل مدينة إضافية تزيد ما يُطلب من حساب ديل أب، وحد سحب أرقام العملاء اليومي مشترك بين كل
                المدن.
              </li>
              <li>التوافق يُحسب بين الطلب والعقار في المدينة نفسها فقط.</li>
            </>
          )}
          {added.some((city) => !city.dealapp) && <li>المدن التي عليها «عقار فقط» ليس فيها طلبات عملاء، لأن الطلبات تأتي من ديل أب.</li>}
          {removed.length > 0 && (
            <li>
              ما سُحب من {removed.map((city) => city.name).join(" و")} يبقى موجودًا، لكن لن يُسحب منها جديد
              بعد الحفظ.
            </li>
          )}
        </ul>
      )}

      {save.kind === "saved" && (
        <p className="mt-3 text-sm font-medium text-emerald-700" role="status">
          حُفظت المدن. السحب الجاري الآن يكمل بمدنه، والتغيير يبدأ من السحب الذي بعده.
        </p>
      )}
      {save.kind === "error" && (
        <p className="mt-3 text-sm font-medium text-red-600" role="alert">
          {save.message}
        </p>
      )}
    </section>
  );
}
