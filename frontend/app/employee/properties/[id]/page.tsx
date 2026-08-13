import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { PropertyDetail } from "@/lib/types";
import ImageGallery from "@/components/ImageGallery";

export const dynamic = "force-dynamic";

const specRows = (property: PropertyDetail) =>
  [
    ["نوع العقار", property.property_type],
    ["تصنيف العقار", property.property_category],
    ["الغرض", property.purpose],
    ["المساحة", property.area ? `${property.area} م²` : null],
    ["غرف", property.rooms],
    ["دورات مياه", property.bathrooms],
    ["الصالات", property.livings],
    ["الدور", property.floor],
    ["العمر", property.age],
    ["الواجهة", property.facade],
    ["عرض الشارع", property.street_width],
    ["الحي", property.district],
    ["المدينة", property.city],
    ["المنطقة", property.region],
    ["الشارع", property.street],
    ["رقم الرخصة", property.license_number],
    ["رقم المخطط", property.plan_number],
    ["حالة الإعلان", property.status],
    ["مالك العقار", property.owner?.name],
    ["جوال المالك", property.owner?.phone],
    ["اسم المعلن", property.advertiser_name],
    ["جوال المعلن", property.advertiser_phone],
    ["اسم الوسيط", property.agent_name],
    ["جوال الوسيط", property.agent_phone],
  ].filter(([, v]) => v !== null && v !== undefined && v !== "");

export default async function EmployeePropertyDetailPage({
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

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2">
          <ImageGallery images={property.images} title={property.title} />

          <div className="mt-8">
            <h1 className="text-2xl md:text-3xl font-black text-navy">
              {property.title}
            </h1>
            <p className="text-3xl font-black text-navy mt-4">
              {property.price_display}
              <span className="text-base font-bold text-slate-400"> ريال</span>
            </p>

            {property.description && (
              <div className="mt-6">
                <h2 className="font-black text-lg text-navy mb-2">الوصف</h2>
                <p className="text-slate-700 leading-relaxed whitespace-pre-line">
                  {property.description}
                </p>
              </div>
            )}
          </div>
        </div>

        <aside className="lg:col-span-1">
          <div className="bg-white rounded-2xl border border-slate-100 shadow-md p-5">
            <h2 className="font-black text-lg text-navy mb-3">تفاصيل العقار</h2>
            <dl className="grid grid-cols-1 gap-3">
              {specRows(property).map(([label, value]) => (
                <div key={label as string} className="flex justify-between border-b border-slate-50 pb-2">
                  <dt className="text-xs font-bold text-slate-400">{label}</dt>
                  <dd className="font-bold text-slate-800 text-sm">{value}</dd>
                </div>
              ))}
            </dl>
          </div>
        </aside>
      </div>
    </div>
  );
}
