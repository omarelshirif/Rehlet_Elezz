import type { PhonePullStatus } from "@/lib/sync";

const number = (value: number): string => value.toLocaleString("en-US");

/** How much of each source's daily number limit is used, in the sync tables' own style. */
export default function SyncPhonePulls({ pulls }: { pulls: PhonePullStatus[] }) {
  return (
    <section className="mt-8" aria-labelledby="phone-pulls">
      <h2 id="phone-pulls" className="text-2xl font-bold text-navy">
        سحب أرقام العملاء
      </h2>
      <p className="mt-1 mb-4 text-sm text-slate-600">
        كل مصدر يسجّل طلب الرقم على حسابك عنده، فلكل واحد حد في آخر 24 ساعة يقف عنده السحب التلقائي.
      </p>

      <div className="overflow-x-auto rounded-xl border border-line bg-white">
        <table className="w-full text-start">
          <thead className="table-head">
            <tr>
              <th scope="col" className="px-4 py-2.5 text-start font-medium">المصدر</th>
              <th scope="col" className="px-3 py-2.5 text-start font-medium">المسحوب من الحد</th>
              <th scope="col" className="px-3 py-2.5 text-start font-medium">أرقام وصلت</th>
              <th scope="col" className="hidden px-3 py-2.5 text-start font-medium sm:table-cell">المتبقي اليوم</th>
              <th scope="col" className="hidden px-4 py-2.5 text-start font-medium md:table-cell">عملاء بانتظار رقم</th>
            </tr>
          </thead>
          <tbody>
            {pulls.map((pull) => {
              const left = Math.max(0, pull.limit - pull.used);
              const share = pull.limit > 0 ? Math.min(100, Math.round((pull.used / pull.limit) * 100)) : 0;
              const full = left === 0;
              return (
                <tr key={pull.source} className="border-t border-line align-top">
                  <td className={`border-s-[3px] ${full ? "border-s-amber-500" : "border-s-emerald-500"} px-3 py-3 sm:px-4`}>
                    <span className="font-bold text-navy">{pull.label}</span>
                    <p className="mt-1 text-xs text-slate-500">
                      {pull.automatic ? "السحب التلقائي يعمل" : "السحب التلقائي متوقف، والزر اليدوي يعمل"}
                    </p>
                  </td>
                  <td className="px-3 py-3">
                    <span className="text-sm font-bold text-navy" dir="ltr">
                      {number(pull.used)} / {number(pull.limit)}
                    </span>
                    <span className="mt-1.5 block h-1.5 w-28 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
                      <span
                        className={`block h-full rounded-full ${full ? "bg-amber-500" : "bg-emerald-500"}`}
                        style={{ width: `${share}%` }}
                      />
                    </span>
                    {full && <span className="mt-1 block text-xs font-medium text-amber-700">وصل الحد، يكمل بعد مرور 24 ساعة</span>}
                  </td>
                  <td className="px-3 py-3 text-sm text-slate-700">
                    <span className="font-bold text-navy">{number(pull.found)}</span>
                    {pull.used > pull.found && (
                      <span className="block text-xs text-slate-500">{number(pull.used - pull.found)} بدون رقم</span>
                    )}
                  </td>
                  <td className="hidden px-3 py-3 text-sm whitespace-nowrap text-slate-600 sm:table-cell">{number(left)}</td>
                  <td className="hidden px-4 py-3 text-sm whitespace-nowrap text-slate-600 md:table-cell">{number(pull.waiting)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
