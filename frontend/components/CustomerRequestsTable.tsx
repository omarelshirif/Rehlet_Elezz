import Link from "next/link";
import type { CustomerRequest } from "@/lib/types";
import SourceDate, { SeriousBadge } from "@/components/SourceDate";
import { editRequestHref } from "@/lib/list-params";

function RequestStatus({ req }: { req: CustomerRequest }) {
  if (req.hidden_by_staff) return <span className="text-slate-500 font-medium">محذوف من القائمة</span>;
  if (!req.is_active) return <span className="text-red-600 font-medium">انتهى عند المصدر</span>;
  return <span className="text-emerald-700 font-medium">ساري</span>;
}

/** Requests of one customer, on the customer's page. */
export default function CustomerRequestsTable({
  requests,
  backTo,
}: {
  requests: CustomerRequest[];
  /** The customer's page, for the edit form to return to after saving. */
  backTo: string;
}) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="table-head">
          <th className="p-4">الطلب</th>
          <th className="p-4">المدينة / الحي</th>
          <th className="p-4">السعر</th>
          <th className="p-4">تاريخ الطلب</th>
          <th className="p-4">الحالة</th>
          <th className="p-4">التوافقات</th>
          <th className="p-4">المسؤول</th>
          <th className="p-4"></th>
        </tr>
      </thead>
      <tbody>
        {requests.map((req) => (
          <tr key={req.id} className="border-t border-line align-top">
            <td className="p-4">
              <div className="font-medium text-slate-800">
                {req.title || `${req.property_type} ${req.purpose}`.trim()}
              </div>
              <div className="text-xs text-slate-500 font-normal">
                {[req.property_category || req.property_type, req.area].filter(Boolean).join(" · ")}
              </div>
              <div className="mt-1 flex flex-wrap gap-1">
                {req.is_serious && <SeriousBadge />}
                {req.is_agency_request && (
                  <span className="badge badge-navy-soft">
                    طلب مباشر
                  </span>
                )}
              </div>
              {req.staff_notes && (
                <p className="mt-2 text-xs font-normal text-slate-600 whitespace-pre-line bg-gold/10 rounded-lg px-2 py-1">
                  {req.staff_notes}
                </p>
              )}
            </td>
            <td className="p-4">{[req.district, req.city].filter(Boolean).join(" - ")}</td>
            <td className="p-4 font-medium">{req.price_display || "—"}</td>
            <td className="p-4">
              <SourceDate date={req.requested_at} addedAt={req.created_at} />
            </td>
            <td className="p-4">
              <RequestStatus req={req} />
            </td>
            <td className="p-4">
              <div className="font-medium">{req.visible_matches} متاح</div>
              <div className="text-xs text-slate-500 font-normal">أُرسل له {req.sent_matches}</div>
            </td>
            <td className="p-4">{req.assigned_to_name || "—"}</td>
            <td className="p-4">
              <div className="flex flex-col gap-1 whitespace-nowrap">
                <Link href={`/employee/matches/${req.id}`} className="text-navy font-medium underline">
                  صفحة التوافقات
                </Link>
                {!req.hidden_by_staff && (
                  <Link href={editRequestHref(req.id, backTo)} className="text-navy font-medium underline">
                    تعديل الطلب
                  </Link>
                )}
                {req.link?.startsWith("http") && (
                  <a href={req.link} target="_blank" rel="noopener noreferrer" className="text-navy font-medium underline">
                    {req.link.includes("dealapp.sa") ? "المصدر: ديل أب" : "رابط المصدر"}
                  </a>
                )}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
