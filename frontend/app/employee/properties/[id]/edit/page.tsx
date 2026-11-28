import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { PropertyDetail, RequestFormOptions, StaffMember } from "@/lib/types";
import EditForm, { type EditField } from "@/components/EditForm";
import PropertyImagesEditor from "@/components/PropertyImagesEditor";
import PropertyVideosEditor from "@/components/PropertyVideosEditor";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "تعديل عقار" };

/** The list the listing is found in, to return to once it is deleted. */
function listOf(property: PropertyDetail): string {
  if (property.listing_kind === "owner") return "/employee/owner-properties";
  if (property.listing_kind === "broker") return "/employee/broker-properties";
  return `/employee/properties?type=${property.is_agency_property ? "agency" : "customer"}`;
}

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
  const [staff, options] = await Promise.all([
    employeeFetch<StaffMember[]>("/employee/staff/"),
    // The same cities and districts the request forms choose from: one spelling of a
    // district on both sides is what lets a request find the listing.
    employeeFetch<RequestFormOptions>("/employee/request-options/"),
  ]);
  // What the listing has now stays choosable even when the menus don't list it.
  const menu = (choices: readonly string[], current: string | null | undefined) =>
    [...new Set([current ?? "", ...choices])]
      .filter((choice) => choice || !current)
      .map((choice) => ({ value: choice, label: choice || "اختر" }));
  // Someone who no longer works here can't be chosen, but stays shown while the listing is still theirs.
  const formerManager =
    property.manager != null && !staff.some((member) => member.id === property.manager)
      ? [{ value: String(property.manager), label: `${property.manager_name ?? "موظف سابق"} (حسابه معطَّل)` }]
      : [];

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
    { name: "price_display", label: "السعر", type: "price" },
    { name: "area", label: "المساحة (م²)", type: "number" },
    {
      name: "city",
      label: "المدينة",
      type: "select",
      blankAsText: true,
      options: menu(options.cities.map((city) => city.name), property.city),
    },
    {
      name: "district",
      label: "الحي",
      type: "select",
      blankAsText: true,
      choicesBy: { field: "city", choices: options.districts },
      hint: "تغيير المدينة يفرّغ الحي، لأن لكل مدينة أحياءها.",
    },
    {
      name: "region",
      label: "المنطقة",
      type: "select",
      blankAsText: true,
      options: menu(options.regions, property.region),
    },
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
        ...formerManager,
        ...staff.map((member) => ({ value: String(member.id), label: member.name })),
      ],
      hint: formerManager.length > 0 ? "المسؤول الحالي حسابه معطَّل: اختر موظفًا آخر أو «غير مسند»." : undefined,
    },
    { name: "description", label: "الوصف", type: "textarea", wide: true },
    { name: "features", label: "المميزات", type: "textarea", wide: true },
    {
      name: "is_agency_property",
      label: "عقار خاص بالوكالة",
      type: "checkbox",
      hint:
        "فعّلها فقط لعقار تسوّقه الوكالة نفسها: يُعرض للزوار وللموظفين تحت «عقاراتنا»، ويظهر عليه اسم الشخص المسؤول ورقمه إن كُتبا. لا تفعّلها لإعلان مسحوب من مصدر آخر.",
    },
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
          <h1 className="page-title">تعديل العقار</h1>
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
          afterDelete={listOf(property)}
          deleteLabel="حذف العقار"
          // A listing added by hand is removed for good; a synced one is only hidden, since
          // the next sync would bring a deleted one back.
          deleteConfirm={
            property.external_id
              ? "هل تريد حذف هذا العقار؟ سيُخفى عن الزوار ومن التوافقات، ويمكن إرجاعه من تبويب «المحذوفة»."
              : "هل تريد حذف هذا العقار؟ هذا عقار مضاف يدويًا: سيُحذف نهائيًا مع صوره وتوافقاته وسجل ما أُرسل، ولا يمكن إرجاعه."
          }
        />
        <PropertyImagesEditor propertyId={property.id} initialImages={property.editable_images ?? []} />
        <PropertyVideosEditor propertyId={property.id} initialVideos={property.videos ?? []} />
      </div>
    </div>
  );
}
