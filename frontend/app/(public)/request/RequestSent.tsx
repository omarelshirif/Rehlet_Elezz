import Link from "next/link";

interface Props {
  /** The request's number at the office; null when the service didn't say it. */
  number: number | null;
  /** What was asked, in one line. */
  summary: string;
  phone: string;
  /** Sent from an account: it can be followed under "طلباتي". */
  fromAccount: boolean;
}

/** What the visitor sees once the request is in: its number to quote, what it asked for, and
 * what happens next. */
export default function RequestSent({ number, summary, phone, fromAccount }: Props) {
  return (
    <div className="container mx-auto px-4 py-20">
      <div role="status" className="max-w-lg mx-auto bg-emerald-50 border border-emerald-200 rounded-xl p-8 text-center">
        <h1 className="text-2xl font-bold text-emerald-700 mb-3">تم استلام طلبك بنجاح</h1>
        {number !== null && (
          <p className="mb-4 rounded-lg border border-emerald-200 bg-white p-4">
            <span className="block text-sm text-slate-500">رقم الطلب</span>
            <bdi dir="ltr" className="block text-2xl font-bold text-navy tabular-nums">
              {number}
            </bdi>
            <span className="block text-xs text-slate-500">اذكر هذا الرقم عند تواصلك معنا بخصوص الطلب.</span>
          </p>
        )}
        <p className="text-sm font-medium text-slate-800">
          <span className="font-normal text-slate-500">طلبك: </span>
          {summary}
        </p>
        <p className="mt-3 text-emerald-700 font-normal">
          سيتواصل معك فريقنا على الرقم <bdi dir="ltr">{phone}</bdi> عند توفّر عقار يناسب طلبك.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <Link href="/" className="btn btn-primary">
            تصفّح العقارات
          </Link>
          {fromAccount && (
            <Link href="/account/requests" className="btn btn-outline">
              متابعة طلباتي
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}
