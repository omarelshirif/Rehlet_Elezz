import type { AskingFigure, ValuationFigure } from "@/lib/types";

const number = (value: number): string => Math.round(value).toLocaleString("en-US");

/** Either side of the average an asking price is still called close to it. */
const NEAR = 0.1;

function Line({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-t border-line py-2 first:border-t-0">
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="font-bold text-navy">{children}</dd>
    </div>
  );
}

function Change({ percent }: { percent: number }) {
  if (percent === 0) return <span className="font-normal text-slate-500">بلا تغيّر</span>;
  return (
    <span className={percent > 0 ? "text-emerald-700" : "text-red-700"}>
      {percent > 0 ? "ارتفاع" : "انخفاض"} <span dir="ltr">{Math.abs(percent)}%</span>
    </span>
  );
}

function Value({ average, area }: { average: number; area: number }) {
  if (area <= 0) return null;
  return (
    <div className="mt-3 rounded-lg border border-gold/40 bg-amber-50 px-4 py-3">
      <p className="text-xs text-slate-600">
        القيمة المرجعية لمساحة <span dir="ltr">{number(area)}</span> م²
      </p>
      <p className="mt-1 text-xl font-bold text-navy">
        <span dir="ltr">{number(average * area)}</span> ر.س
      </p>
      <p className="mt-1 text-xs text-slate-600">
        النطاق القريب (±10%): من <span dir="ltr">{number(average * area * (1 - NEAR))}</span> إلى{" "}
        <span dir="ltr">{number(average * area * (1 + NEAR))}</span> ر.س
      </p>
    </div>
  );
}

function Card({ title, source, children }: { title: string; source: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line p-4">
      <h4 className="font-bold text-navy">{title}</h4>
      <p className="mb-2 text-xs text-slate-500">{source}</p>
      {children}
    </div>
  );
}

const Nothing = ({ children }: { children: React.ReactNode }) => (
  <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">{children}</p>
);

const Weak = ({ children }: { children: React.ReactNode }) => (
  <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">{children}</p>
);

interface Props {
  deals: ValuationFigure | undefined;
  asking: AskingFigure | undefined;
  area: number;
  /** The year the deals were made in, in words; null before the Authority's figures are pulled. */
  period: string | null;
  previousPeriod: string | null;
  minDeals: number;
  minListings: number;
}

/** One kind of unit in one district: what it sold for, and what the listings ask for it. */
export default function ValuationAnswer({ deals, asking, area, period, previousPeriod, minDeals, minListings }: Props) {
  const gap = deals && asking ? Math.round((asking.average / deals.average - 1) * 100) : null;
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-2">
        <Card title="الصفقات المسجّلة" source="مرجع الهيئة العامة للعقار">
          {deals ? (
            <>
              <dl>
                <Line label="متوسط سعر المتر">
                  <span dir="ltr">{number(deals.average)}</span> ر.س
                </Line>
                <Line label={`الصفقات خلال ${period ?? "آخر سنة"}`}>
                  <span dir="ltr">{number(deals.deals)}</span> صفقة
                </Line>
                <Line label={`عن ${previousPeriod ?? "السنة السابقة"}`}>
                  {deals.change === null ? <span className="font-normal text-slate-500">غير متاح</span> : <Change percent={deals.change} />}
                </Line>
              </dl>
              <Value average={deals.average} area={area} />
              {!deals.enough && (
                <Weak>
                  الصفقات أقل من <span dir="ltr">{minDeals}</span>، فالمتوسط ضعيف الدلالة.
                </Weak>
              )}
            </>
          ) : (
            <Nothing>
              {period ? `لا توجد صفقات منشورة لهذا النوع في هذا الحي خلال ${period}.` : "لم تُسحب أرقام الهيئة بعد."}
            </Nothing>
          )}
        </Card>

        <Card title="المعروض حاليًا" source="مرجعنا: إعلانات البيع المعروضة الآن على المنصة">
          {asking ? (
            <>
              <dl>
                <Line label="متوسط سعر المتر المطلوب">
                  <span dir="ltr">{number(asking.average)}</span> ر.س
                </Line>
                <Line label="الإعلانات المحسوبة">
                  <span dir="ltr">{number(asking.listings)}</span> إعلان
                </Line>
              </dl>
              <Value average={asking.average} area={area} />
              {!asking.enough && (
                <Weak>
                  الإعلانات أقل من <span dir="ltr">{minListings}</span>، فالمتوسط ضعيف الدلالة.
                </Weak>
              )}
            </>
          ) : (
            <Nothing>لا توجد إعلانات بيع معروضة الآن لهذا النوع في هذا الحي بسعر ومساحة.</Nothing>
          )}
        </Card>
      </div>

      {gap !== null && (
        <p className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-700">
          {gap === 0 ? (
            "المعروض يساوي متوسط الصفقات المسجّلة."
          ) : (
            <>
              المعروض {gap > 0 ? "أعلى من" : "أقل من"} متوسط الصفقات المسجّلة بـ{" "}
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
