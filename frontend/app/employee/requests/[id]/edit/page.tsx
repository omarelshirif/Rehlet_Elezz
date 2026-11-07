import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { PropertyRequestItem, StaffMember } from "@/lib/types";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import EditForm, { type EditField } from "@/components/EditForm";

export const dynamic = "force-dynamic";

export default async function EditRequestPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  let request: PropertyRequestItem;
  try {
    request = await employeeFetch<PropertyRequestItem>(`/employee/requests/${id}/`);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }
  const staff = await employeeFetch<StaffMember[]>("/employee/staff/");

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
    { name: "property_type", label: "نوع العقار المطلوب" },
    { name: "city", label: "المدينة" },
    { name: "region", label: "المنطقة" },
    { name: "district", label: "الأحياء (افصل بينها بـ -)", wide: true },
    { name: "area", label: "المساحة المطلوبة" },
    { name: "min_price", label: "أقل ميزانية", type: "number" },
    { name: "max_price", label: "أعلى ميزانية", type: "number" },
    {
      name: "assigned_to",
      label: "الموظف المسؤول",
      type: "select",
      options: [
        { value: "", label: "غير مسند" },
        ...staff.map((member) => ({ value: String(member.id), label: member.name })),
      ],
    },
  ];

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
    assigned_to: request.assigned_to == null ? "" : String(request.assigned_to),
  };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-center justify-between mb-2 gap-3 flex-wrap">
          <h1 className="text-2xl font-bold text-navy">تعديل طلب: {request.customer?.name}</h1>
          <Link href="/employee/requests" className="text-navy font-medium underline">
            رجوع للطلبات
          </Link>
        </div>
        <p className="text-slate-600 font-normal mb-6">
          رقم العميل:{" "}
          <CustomerPhoneEditor customerId={request.customer.id} initialPhone={request.customer.phone} />
        </p>
        <EditForm
          fields={fields}
          initial={initial}
          endpoint={`/api/employee/requests/${id}`}
          afterSave="/employee/requests"
          afterDelete="/employee/requests"
          deleteLabel="حذف الطلب"
          deleteConfirm="هل تريد حذف هذا الطلب؟ لن يظهر في الطلبات ولا في المطابقات."
        />
      </div>
    </div>
  );
}
