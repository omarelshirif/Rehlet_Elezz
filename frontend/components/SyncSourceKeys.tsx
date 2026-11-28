"use client";

import { useState } from "react";
import { exactTime, type SourceKeyStatus } from "@/lib/sync";

interface Props {
  keys: readonly SourceKeyStatus[];
  /** Called after a key is saved or deleted, so the panel shows its new state. */
  onChanged: () => void;
}

type Busy = { kind: "idle" } | { kind: "working" } | { kind: "error"; message: string };

/** Where an employee finds each source's key in their own browser, after signing in there. */
const HOW_TO: Readonly<Record<string, readonly string[]>> = {
  dealapp: [
    "افتح dealapp.sa في متصفحك وسجّل دخولك.",
    "اضغط F12 وافتح تبويب Network، ثم حدّث الصفحة.",
    "اضغط على أي طلب ذاهب إلى api.dealapp.sa.",
    "من Request Headers انسخ قيمة authorization والصقها في الخانة.",
  ],
  haraj: [
    "افتح haraj.com.sa في متصفحك وسجّل دخولك.",
    "اضغط F12 وافتح تبويب Application.",
    "من القائمة الجانبية اختر Cookies ثم https://haraj.com.sa.",
    "انسخ قيمة accessToken والصقها في الخانة.",
  ],
};

// The same dot, word and edge colours the pulls table uses for its states.
const LOOKS = {
  saved: { text: "محفوظ", dot: "bg-emerald-500", word: "text-emerald-700", edge: "border-s-emerald-500" },
  old: { text: "من ملف الإعدادات", dot: "bg-gold", word: "text-gold-deep", edge: "border-s-gold" },
  bad: { text: "", dot: "bg-red-500", word: "text-red-600", edge: "border-s-red-500" },
  none: { text: "غير محفوظ", dot: "bg-slate-300", word: "text-slate-500", edge: "border-s-slate-200" },
} as const;

// How Django's description of a key opens when no pull reads it (listings/source_keys.py).
// Such a source gets a line of information instead of a box asking for a key nothing uses.
const UNUSED = "غير مستخدم";

function errorDetail(value: unknown): string {
  if (typeof value === "object" && value !== null && "detail" in value && typeof value.detail === "string") {
    return value.detail;
  }
  return "تعذر الحفظ، حاول مرة أخرى";
}

/** Where a key stands: its state word, and a line under it when it needs replacing. */
function standing(key: SourceKeyStatus): { look: (typeof LOOKS)[keyof typeof LOOKS]; text: string; note: string } {
  if (key.origin && key.refused_at) {
    return { look: LOOKS.bad, text: "مرفوض", note: "المصدر رفضه، احفظ مفتاحًا جديدًا" };
  }
  if (key.origin && key.expired) return { look: LOOKS.bad, text: "منتهٍ", note: "احفظ مفتاحًا جديدًا" };
  if (key.origin === "page") return { look: LOOKS.saved, text: LOOKS.saved.text, note: "" };
  if (key.origin === "environment") return { look: LOOKS.old, text: LOOKS.old.text, note: "ما تحفظه هنا يحل محله" };
  return { look: LOOKS.none, text: LOOKS.none.text, note: "" };
}

function KeyRow({ sourceKey, onChanged }: { sourceKey: SourceKeyStatus; onChanged: () => void }) {
  const [pasted, setPasted] = useState("");
  const [busy, setBusy] = useState<Busy>({ kind: "idle" });
  const [showSteps, setShowSteps] = useState(false);
  const state = standing(sourceKey);
  const unused = sourceKey.use.startsWith(UNUSED);
  // Unused and none saved: the row only informs, with no state, dates or box to fill.
  const nothingToShow = unused && !sourceKey.origin;
  const steps = unused ? undefined : HOW_TO[sourceKey.source];
  const expires = sourceKey.expires_at ? exactTime(sourceKey.expires_at) : "غير معروف";
  const updated = sourceKey.origin === "page" ? exactTime(sourceKey.saved_at) : "";

  const send = async (method: "PUT" | "DELETE") => {
    setBusy({ kind: "working" });
    try {
      const res = await fetch(`/api/employee/sync/keys/${sourceKey.source}`, {
        method,
        headers: { "Content-Type": "application/json" },
        body: method === "PUT" ? JSON.stringify({ value: pasted }) : undefined,
      });
      if (!res.ok) {
        setBusy({ kind: "error", message: errorDetail(await res.json().catch(() => null)) });
        return;
      }
      // The key leaves the page as soon as it is saved; nothing sends it back.
      setPasted("");
      setBusy({ kind: "idle" });
      onChanged();
    } catch {
      setBusy({ kind: "error", message: "تعذر الاتصال بالخادم، حاول مرة أخرى" });
    }
  };

  // A key nothing reads: nothing to paste, only a key saved earlier to take away.
  const unusedControls =
    sourceKey.origin === "page" ? (
      <button
        type="button"
        onClick={() => void send("DELETE")}
        disabled={busy.kind === "working"}
        className="rounded-lg px-2.5 py-1.5 text-sm font-medium whitespace-nowrap text-red-600 hover:bg-red-50 disabled:opacity-50"
      >
        حذف المفتاح المحفوظ
      </button>
    ) : (
      <span className="text-sm text-slate-500">لا يحتاج مفتاحًا</span>
    );

  // Shown in the row on wide screens and on a line of its own under it on narrow ones.
  const controls = unused ? unusedControls : (
    <form
      className="flex flex-wrap items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        void send("PUT");
      }}
    >
      <input
        type="password"
        value={pasted}
        onChange={(event) => setPasted(event.target.value)}
        placeholder="الصق المفتاح هنا"
        aria-label={`مفتاح ${sourceKey.label}`}
        autoComplete="off"
        spellCheck={false}
        dir="ltr"
        className="min-w-0 flex-1 rounded-lg border border-line px-3 py-1.5 text-sm"
      />
      <button
        type="submit"
        disabled={busy.kind === "working" || pasted.trim() === ""}
        className="btn btn-primary px-4 py-1.5 text-sm hover:bg-slate-700 disabled:cursor-not-allowed disabled:bg-slate-300"
      >
        {busy.kind === "working" ? "جارِ الحفظ" : "حفظ"}
      </button>
      {sourceKey.origin === "page" && (
        <button
          type="button"
          onClick={() => void send("DELETE")}
          disabled={busy.kind === "working"}
          className="rounded-lg px-2.5 py-1.5 text-sm font-medium whitespace-nowrap text-red-600 hover:bg-red-50 disabled:opacity-50"
        >
          حذف
        </button>
      )}
    </form>
  );

  return (
    <>
      <tr className="border-t border-line align-top">
        <td className={`border-s-[3px] ${state.look.edge} px-3 py-3 sm:px-4`}>
          <span className="font-bold text-navy">{sourceKey.label}</span>
          <p className="mt-1 text-xs text-slate-500">{sourceKey.use}.</p>
          {!nothingToShow && <p className="mt-1 text-xs text-slate-500 sm:hidden">ينتهي في: {expires}</p>}
          {steps && (
            <button
              type="button"
              onClick={() => setShowSteps((open) => !open)}
              aria-expanded={showSteps}
              className="mt-1 text-xs font-medium text-navy underline"
            >
              {showSteps ? "إخفاء طريقة جلب المفتاح" : "طريقة جلب المفتاح"}
            </button>
          )}
        </td>

        <td className="px-2 py-3 sm:px-3">
          <span className={`flex items-center gap-2 text-sm font-bold whitespace-nowrap ${state.look.word}`}>
            <span className={`h-2 w-2 rounded-full ${state.look.dot}`} aria-hidden="true" />
            {nothingToShow ? "غير مطلوب" : state.text}
          </span>
          {state.note && !unused && <span className="mt-0.5 block ps-4 text-xs text-slate-500">{state.note}</span>}
        </td>

        <td className="hidden px-3 py-3 text-sm whitespace-nowrap text-slate-600 sm:table-cell">
          {nothingToShow ? "—" : expires}
        </td>

        <td className="hidden px-3 py-3 text-sm whitespace-nowrap text-slate-600 lg:table-cell">
          {nothingToShow ? "—" : updated || "لم يُحفظ هنا"}
        </td>

        <td className="hidden px-4 py-3 md:table-cell">{controls}</td>
      </tr>

      <tr className="md:hidden">
        <td colSpan={5} className="px-3 pb-3">
          {controls}
        </td>
      </tr>

      {busy.kind === "error" && (
        <tr>
          <td colSpan={5} className="px-4 pb-3 text-sm font-medium text-red-600" role="alert">
            {busy.message}
          </td>
        </tr>
      )}

      {showSteps && steps && (
        <tr>
          <td colSpan={5} className="px-4 pb-4">
            <div className="rounded-lg bg-slate-50 p-4 text-sm text-slate-700">
              <ol className="list-decimal space-y-1 ps-5">
                {steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
              <p className="mt-2 text-xs text-slate-500">
                المفتاح يدخل على حسابك عند المصدر، فلا تشاركه مع أحد. بعد الحفظ لا يظهر هنا مرة أخرى.
              </p>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

export default function SyncSourceKeys({ keys, onChanged }: Props) {
  if (keys.length === 0) return null;

  return (
    <section className="mt-8" aria-labelledby="source-keys">
      <h2 id="source-keys" className="page-title">
        مفاتيح المصادر
      </h2>
      <p className="mt-1 mb-4 text-sm text-slate-600">
        مفتاح حسابك عند كل مصدر. السحب يقرأ المحفوظ هنا في بداية كل دورة.
      </p>

      <div className="card overflow-x-auto">
        <table className="w-full text-start">
          <thead className="table-head">
            <tr>
              <th scope="col" className="px-4 py-2.5 text-start font-medium">المصدر</th>
              <th scope="col" className="px-3 py-2.5 text-start font-medium">الحالة</th>
              <th scope="col" className="hidden px-3 py-2.5 text-start font-medium sm:table-cell">ينتهي في</th>
              <th scope="col" className="hidden px-3 py-2.5 text-start font-medium lg:table-cell">آخر تحديث</th>
              <th scope="col" className="hidden px-4 py-2.5 text-start font-medium md:table-cell">المفتاح</th>
            </tr>
          </thead>
          <tbody>
            {keys.map((sourceKey) => (
              <KeyRow key={sourceKey.source} sourceKey={sourceKey} onChanged={onChanged} />
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
