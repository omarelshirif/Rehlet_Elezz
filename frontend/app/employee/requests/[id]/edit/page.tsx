import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { PropertyRequestItem, RequestFormOptions, StaffMember } from "@/lib/types";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import { phoneSourceOf } from "@/lib/phone-source";
import { backPath } from "@/lib/list-params";
import EditForm, { type EditField } from "@/components/EditForm";
import CustomerLink from "@/components/CustomerLink";
import { formatDate } from "@/components/SourceDate";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "تعديل طلب" };

const REQUESTS_LIST = "/employee/requests";

export default async function EditRequestPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ back?: string | string[] }>;
}) {
  const { id } = await params;
  // The list, matches page or customer file the edit was opened from: saving returns there.
  const back = backPath((await searchParams).back, REQUESTS_LIST);
  let request: PropertyRequestItem;
  try {
    request = await employeeFetch<PropertyRequestItem>(`/employee/requests/${id}/`);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }
  const [staff, options] = await Promise.all([
    employeeFetch<StaffMember[]>("/employee/staff/"),
    employeeFetch<RequestFormOptions>("/employee/request-options/"),
  ]);
  // What the request has now stays choosable even when no listing has it.
  const menu = (choices: readonly string[], current: string | null | undefined) =>
    [...new Set([current ?? "", ...choices])]
      .filter((choice) => choice || !current)
      .map((choice) => ({ value: choice, label: choice || "اختر" }));
  // Someone who no longer works here can't be chosen, but stays shown while the request is
  // still theirs: the menu would otherwise read "غير مسند" for a request that is assigned.
  const formerAssignee =
    request.assigned_to != null && !staff.some((member) => member.id === request.assigned_to)
      ? [{ value: String(request.assigned_to), label: `${request.assigned_to_name ?? "موظف سابق"} (حسابه معطَّل)` }]
      : [];

  const fields: EditField[] = [
    {
      name: "purpose",
      label: "الغرض",
      type: "select",
      options: [
        { value: "للبيع", label: "شراء" },
        { value: "للإيجار", label: "إيجار" },
      ],
    },
    {
      name: "property_type",
      label: "نوع العقار المطلوب",
      type: "select",
      blankAsText: true,
      options: menu(options.property_types, request.property_type),
    },
    {
      name: "city",
      label: "المدينة",
      type: "select",
      blankAsText: true,
      options: menu(options.cities.map((city) => city.name), request.city),
    },
    {
      name: "region",
      label: "المنطقة",
      type: "select",
      blankAsText: true,
      options: menu(options.regions, request.region),
    },
    {
      name: "district",
      label: "الأحياء (يمكن اختيار أكثر من حي)",
      type: "multi",
      choicesBy: { field: "city", choices: options.districts },
      wide: true,
      hint: "تغيير المدينة يفرّغ الأحياء المختارة، لأن لكل مدينة أحياءها.",
    },
    { name: "area", label: "المساحة المطلوبة" },
    { name: "min_price", label: "أقل ميزانية", type: "number" },
    { name: "max_price", label: "أعلى ميزانية", type: "number" },
    { name: "min_rooms", label: "أقل عدد غرف", type: "number" },
    { name: "min_bathrooms", label: "أقل عدد دورات مياه", type: "number" },
    { name: "min_livings", label: "أقل عدد صالات", type: "number" },
    { name: "staff_notes", label: "ملاحظات (للموظفين فقط)", type: "textarea", wide: true },
    {
      name: "assigned_to",
      label: "الموظف المسؤول",
      type: "select",
      options: [
        { value: "", label: "غير مسند" },
        ...formerAssignee,
        ...staff.map((member) => ({ value: String(member.id), label: member.name })),
      ],
      hint: formerAssignee.length > 0 ? "المسؤول الحالي حسابه معطَّل: اختر موظفًا آخر أو «غير مسند»." : undefined,
    },
  ];

  // Its source holds a request only while it is open, so a number can be asked for only then.
  const pullSource = request.is_active ? phoneSourceOf(request.link) : undefined;

  const initial = {
    // Forms save "بيع" and sources save "للبيع": both mean the same to matching.
    purpose: ["إيجار", "للإيجار"].includes(request.purpose ?? "") ? "للإيجار" : "للبيع",
    property_type: request.property_type ?? "",
    city: request.city ?? "",
    region: request.region ?? "",
    district: request.district ?? "",
    area: request.area == null ? "" : String(request.area),
    min_price: request.min_price == null ? "" : String(request.min_price),
    max_price: request.max_price == null ? "" : String(request.max_price),
    min_rooms: request.min_rooms == null ? "" : String(request.min_rooms),
    min_bathrooms: request.min_bathrooms == null ? "" : String(request.min_bathrooms),
    min_livings: request.min_livings == null ? "" : String(request.min_livings),
    assigned_to: request.assigned_to == null ? "" : String(request.assigned_to),
    staff_notes: request.staff_notes ?? "",
  };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-center justify-between mb-2 gap-3 flex-wrap">
          <h1 className="page-title">تعديل طلب: <CustomerLink customer={request.customer} className="underline underline-offset-4 hover:text-gold-deep" /></h1>
          <Link href={back} className="text-navy font-medium underline">
            {back === REQUESTS_LIST ? "رجوع للطلبات" : "رجوع بدون حفظ"}
          </Link>
        </div>
        <p className="text-slate-600 font-normal mb-6">
          رقم العميل:{" "}
          <CustomerPhoneEditor
            customerId={request.customer.id}
            initialPhone={request.customer.phone}
            pullFromRequestId={pullSource ? request.id : undefined}
            pullSource={pullSource}
          />
          {request.link?.startsWith("http") && (
            <a
              href={request.link}
              target="_blank"
              rel="noopener noreferrer"
              className="text-navy font-medium underline ms-2"
            >
              {request.link.includes("dealapp.sa") ? "فتح الطلب على ديل أب" : "فتح رابط الطلب"}
            </a>
          )}
        </p>
        {!request.is_active && (
          <p className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-red-600">
            انتهى هذا الطلب عند المصدر{request.source_ended_at ? ` في ${formatDate(request.source_ended_at)}` : ""}، ولم
            يعد يظهر في قوائم التوافقات.
          </p>
        )}
        {request.unmatchable_reason && (
          <p className="mb-4 text-sm text-slate-500">
            لا يمكن توفيقه كما هو الآن: {request.unmatchable_reason}. عدّل الحقل هنا ثم احفظ.
          </p>
        )}
        {request.customer_note && (
          <div className="mb-6 rounded-lg bg-slate-100 px-4 py-3 text-sm">
            <span className="font-bold text-navy">ملاحظة العميل في الطلب</span>
            <p className="mt-1 whitespace-pre-line font-normal text-slate-700">{request.customer_note}</p>
          </div>
        )}
        <EditForm
          fields={fields}
          initial={initial}
          endpoint={`/api/employee/requests/${id}`}
          afterSave={back}
          afterDelete={REQUESTS_LIST}
          deleteLabel="حذف الطلب"
          // A request added by hand is removed for good; a synced one is only hidden, since
          // the next sync would bring a deleted one back.
          deleteConfirm={
            request.external_id
              ? "هل تريد حذف هذا الطلب؟ سيُخفى من الطلبات ومن التوافقات، ويمكن إرجاعه من تبويب «المحذوفة» في صفحة الطلبات."
              : "هل تريد حذف هذا الطلب؟ هذا طلب مضاف يدويًا: سيُحذف نهائيًا مع توافقاته وسجل ما أُرسل للعميل، ولا يمكن إرجاعه."
          }
        />
      </div>
    </div>
  );
}
