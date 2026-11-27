import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { PropertyDetail, StaffMember } from "@/lib/types";
import EditForm, { type EditField } from "@/components/EditForm";
import PropertyImagesEditor from "@/components/PropertyImagesEditor";
import PropertyVideosEditor from "@/components/PropertyVideosEditor";

export const dynamic = "force-dynamic";

export default async function EditPropertyPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  let property: PropertyDetail;
  try {
    property = await employeeFetch<PropertyDetail>(`/employee/properties/${id}/`);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }
  const staff = await employeeFetch<StaffMember[]>("/employee/staff/");

  const fields: EditField[] = [
    { name: "title", label: "العنوان", wide: true },
    {
      name: "purpose",
      label: "الغرض",
      type: "select",
      options: [
        { value: "للبيع", label: "للبيع" },
        { value: "للإيجار", label: "للإيجار" },
        { value: "غير محدد", label: "غير محدد" },
      ],
    },
    { name: "property_type", label: "نوع العقار" },
    { name: "price_display", label: "السعر" },
    { name: "area", label: "المساحة (م²)", type: "number" },
    { name: "city", label: "المدينة" },
    { name: "district", label: "الحي" },
    { name: "region", label: "المنطقة" },
    { name: "street", label: "الشارع" },
    { name: "rooms", label: "الغرف", type: "number" },
    { name: "bathrooms", label: "دورات المياه", type: "number" },
    { name: "livings", label: "الصالات", type: "number" },
    { name: "age", label: "عمر العقار" },
    { name: "license_number", label: "رقم ترخيص الإعلان" },
    { name: "advertiser_name", label: "اسم المعلن / الشركة" },
    { name: "advertiser_phone", label: "جوال المعلن" },
    { name: "agent_name", label: "اسم الشخص المسؤول" },
    { name: "agent_phone", label: "جوال الشخص المسؤول" },
    {
      name: "manager",
      label: "الموظف المسؤول",
      type: "select",
      options: [
        { value: "", label: "غير مسند" },
        ...staff.map((member) => ({ value: String(member.id), label: member.name })),
      ],
    },
    { name: "description", label: "الوصف", type: "textarea", wide: true },
    { name: "features", label: "المميزات", type: "textarea", wide: true },
    { name: "is_agency_property", label: "عقار خاص بالوكالة", type: "checkbox" },
  ];

  const initial = {
    title: property.title,
    purpose: property.purpose ?? "",
    property_type: property.property_type ?? "",
    price_display: property.price_display ?? "",
    area: property.area == null ? "" : String(property.area),
    city: property.city ?? "",
    district: property.district ?? "",
    region: property.region ?? "",
    street: property.street ?? "",
    rooms: property.rooms == null ? "" : String(property.rooms),
    bathrooms: property.bathrooms == null ? "" : String(property.bathrooms),
    livings: property.livings == null ? "" : String(property.livings),
    age: property.age == null ? "" : String(property.age),
    license_number: property.license_number ?? "",
    advertiser_name: property.advertiser_name ?? "",
    advertiser_phone: property.advertiser_phone ?? "",
    agent_name: property.agent_name ?? "",
    agent_phone: property.agent_phone ?? "",
    manager: property.manager == null ? "" : String(property.manager),
    description: property.description ?? "",
    features: property.features ?? "",
    is_agency_property: property.is_agency_property,
  };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-center justify-between mb-6 gap-3 flex-wrap">
          <h1 className="text-2xl font-bold text-navy">تعديل العقار</h1>
          <Link href={`/employee/properties/${id}`} className="text-navy font-medium underline">
            رجوع للعقار
          </Link>
        </div>
        {property.external_id && (
          <p className="bg-amber-50 border border-amber-200 text-amber-800 rounded-lg p-3 text-sm font-medium mb-4">
            هذا الإعلان مسحوب من مصدر خارجي: أي حقل تعدّله هنا يثبت ولا يغيره السحب، وباقي الحقول تتحدث تلقائيًا.
          </p>
        )}
        <EditForm
          fields={fields}
          initial={initial}
          endpoint={`/api/employee/properties/${id}`}
          afterSave={`/employee/properties/${id}`}
          afterDelete="/employee/properties?type=customer"
          deleteLabel="حذف العقار"
          deleteConfirm="هل تريد حذف هذا العقار؟ لن يظهر للزوار ولا في المطابقات."
        />
        <PropertyImagesEditor propertyId={property.id} initialImages={property.images} />
        <PropertyVideosEditor propertyId={property.id} initialVideos={property.videos ?? []} />
      </div>
    </div>
  );
}
