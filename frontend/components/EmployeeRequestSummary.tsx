import Link from "next/link";
import CustomerIdentityBadge from "@/components/CustomerIdentity";
import CustomerLink from "@/components/CustomerLink";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import DeleteRequestButton from "@/components/DeleteRequestButton";
import EmployeeRequestBudget from "@/components/EmployeeRequestBudget";
import RestoreButton from "@/components/RestoreButton";
import SourceDate, { formatDate, SeriousBadge } from "@/components/SourceDate";
import { phoneSourceOf } from "@/lib/phone-source";
import type { PropertyRequestItem } from "@/lib/types";

const CHIP = "bg-slate-100 rounded-full px-3 py-1";
const NOTICE = "mb-4 rounded-xl border border-red-200 border-s-4 border-s-red-500 bg-white px-4 py-3 text-sm text-navy";

interface Props {
  request: PropertyRequestItem;
  /** The request's edit page, told to return to this one. */
  editHref: string;
  /** The match list to go to once the request is deleted. */
  afterDelete: string;
}

/** The request at the top of its matches page: who asked, what for, and whether it is still open. */
export default function EmployeeRequestSummary({ request: req, editHref, afterDelete }: Props) {
  // Staff deleted it: it can be brought back from here, and until then nothing done to it
  // would work (its own address answers "not found").
  const removed = req.hidden_by_staff === true;
  // Its source holds a request only while it is open, so a number can be asked for only then.
  const pullSource = removed || !req.is_active ? undefined : phoneSourceOf(req.link);
  return (
    <>
      {removed && (
        <div className={`${NOTICE} flex flex-wrap items-center justify-between gap-3`}>
          <span>
            <span className="font-bold text-red-600">هذا الطلب محذوف.</span> لا يظهر في قائمة الطلبات ولا في
            قوائم التوافقات. أرجِعه أولًا لتعديله أو لإرسال عقار إلى صاحبه.
          </span>
          <RestoreButton endpoint={`/api/employee/requests/${req.id}/restore`} />
        </div>
      )}
      {!removed && !req.is_active && (
        <p className={NOTICE}>
          <span className="font-bold text-red-600">
            انتهى هذا الطلب عند المصدر{req.source_ended_at ? ` في ${formatDate(req.source_ended_at)}` : ""}.
          </span>{" "}
          لم يعد يظهر في قوائم التوافقات، فتأكد من العميل أنه ما زال يبحث قبل أن ترسل له شيئًا.
        </p>
      )}

      <div className="card mb-6 p-6">
        <h1 className="page-title mb-1">
          طلب: <CustomerLink customer={req.customer} className="underline underline-offset-4 hover:text-gold-deep" />
        </h1>
        <div className="text-slate-500 font-normal">
          {req.customer ? (
            <CustomerPhoneEditor
              customerId={req.customer.id}
              initialPhone={req.customer.phone}
              pullFromRequestId={pullSource ? req.id : undefined}
              pullSource={pullSource}
            />
          ) : (
            "الرقم غير متاح"
          )}
          {req.link?.startsWith("http") && (
            <a
              href={req.link}
              target="_blank"
              rel="noopener noreferrer"
              className="text-navy font-medium underline ms-2"
            >
              {req.link.includes("dealapp.sa") ? "فتح الطلب على ديل أب" : "فتح رابط الطلب"}
            </a>
          )}
          {!removed && (
            <>
              <Link href={editHref} className="text-navy font-medium underline ms-3">
                تعديل الطلب
              </Link>
              {/* Behind a rule, away from the links: beside "تعديل" it was pressed by mistake. */}
              <span className="ms-3 border-s border-line ps-2">
                <DeleteRequestButton
                  requestId={req.id}
                  permanent={!req.external_id}
                  afterDelete={afterDelete}
                  className="rounded-lg px-2.5 py-1.5 text-red-600 font-medium whitespace-nowrap hover:bg-red-50"
                />
              </span>
            </>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-4 text-sm font-medium">
          <CustomerIdentityBadge identity={req.customer?.identity} />
          {req.is_serious && <SeriousBadge />}
          <span className={CHIP}>{req.request_type}</span>
          <span className={CHIP}>
            تاريخ الطلب: <SourceDate date={req.requested_at} addedAt={req.created_at} />
          </span>
          <span className={CHIP}>{req.property_category || req.property_type}</span>
          <span className={CHIP}>{[req.district, req.city].filter(Boolean).join(" - ")}</span>
          {req.price_display && (
            <span className={CHIP}>
              <EmployeeRequestBudget request={req} inline />
            </span>
          )}
          {req.area && <span className={CHIP}>المساحة: {req.area}</span>}
          {req.min_rooms != null && <span className={CHIP}>غرف: {req.min_rooms}+</span>}
          {req.min_bathrooms != null && <span className={CHIP}>دورات مياه: {req.min_bathrooms}+</span>}
          {req.min_livings != null && <span className={CHIP}>صالات: {req.min_livings}+</span>}
          {req.prefers_new && <span className={CHIP}>يفضّل عقارًا جديدًا</span>}
        </div>
        {req.unmatchable_reason && (
          <p className="mt-3 text-sm text-slate-500">
            لا يمكن توفيقه: {req.unmatchable_reason}.
            {!removed && (
              <Link href={editHref} className="ms-2 font-medium text-navy underline">
                تعديل الطلب
              </Link>
            )}
          </p>
        )}
        {req.customer_note && (
          <div className="mt-4 rounded-lg bg-slate-100 px-4 py-3 text-sm">
            <span className="font-bold text-navy">ملاحظة العميل في الطلب</span>
            <p className="mt-1 whitespace-pre-line font-normal text-slate-700">{req.customer_note}</p>
          </div>
        )}
        {req.staff_notes && (
          <div className="mt-4 rounded-lg bg-gold/10 px-4 py-3 text-sm">
            <div className="flex items-center justify-between gap-2 mb-1">
              <span className="font-bold text-gold-deep">ملاحظات</span>
              {!removed && (
                <Link href={editHref} className="text-xs font-medium text-navy underline">
                  تعديل
                </Link>
              )}
            </div>
            <p className="whitespace-pre-line font-normal text-slate-700">{req.staff_notes}</p>
          </div>
        )}
      </div>
    </>
  );
}
