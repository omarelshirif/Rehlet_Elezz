// Small pieces the staff forms share. No state here, so server and client forms can both use them.
import Link from "next/link";
import type { ReactNode } from "react";

/** A control under its name: the name is tied to the control, so a press on it or a screen
 * reader reaching the control finds the other. */
export function FormField({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-slate-600 mb-1">
        {label}
      </label>
      {children}
    </div>
  );
}

/** What a Route Handler answers once the sign-in has run out and can't be renewed. */
export const SESSION_ENDED_STATUS = 401;

/** Where something was refused for an ended session. Signing in happens in another tab, so
 * what was typed here is still here to send again. The two halves of the sentence can be
 * reworded for a place that is not a form. */
export function SessionEndedNote({
  what = "انتهت جلسة الدخول، فلم يُنفَّذ ما طلبته.",
  then = "، ثم عد إلى هنا وأعد المحاولة: ما كتبته باقٍ كما هو.",
}: {
  what?: string;
  then?: string;
}) {
  return (
    <p role="alert" className="text-sm font-medium text-red-600">
      {what}{" "}
      <Link href="/login" target="_blank" className="text-navy underline">
        سجّل الدخول في تبويب جديد
      </Link>
      {then}
    </p>
  );
}

// Latin, Arabic-Indic and Persian digits with thousands separators: what Django reads as a
// number (listings/models.py: parse_price_value). Anything else is kept as text.
const PRICE_AS_NUMBER = /^[\d٠-٩۰-۹,]+$/;

/** Whether a typed price will work as a number: the price filters, the sort by price and the
 * comparison with the market all skip a listing whose price is text. Empty is not a problem. */
export function priceReadsAsNumber(text: string): boolean {
  const value = text.trim();
  return value === "" || PRICE_AS_NUMBER.test(value);
}

/** The line under a price field: how to write it, and a warning once it stops being a number. */
export function PriceHint({ value }: { value: string }) {
  if (priceReadsAsNumber(value)) {
    return <p className="mt-1 text-xs text-slate-500">بالريال وبالأرقام فقط، مثل 1300000.</p>;
  }
  return (
    <p role="status" className="mt-1 text-xs font-medium text-warning">
      اكتب المبلغ بالأرقام فقط، مثل 1300000. سعر مكتوب بالكلمات يُحفظ كما هو، لكن العقار لا يدخل في فلاتر
      السعر ولا الترتيب بالسعر ولا مقارنة السوق.
    </p>
  );
}
