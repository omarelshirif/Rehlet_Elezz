import { apiGet, ApiError } from "@/lib/api";
import type { PropertyDetail } from "@/lib/types";
import ImageGallery from "@/components/ImageGallery";
import InquiryForm from "@/components/InquiryForm";
import { notFound } from "next/navigation";

export const dynamic = "force-dynamic";

async function getProperty(id: string): Promise<PropertyDetail | null> {
  try {
    return await apiGet<PropertyDetail>(`/properties/${id}/`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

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
  ].filter(([, v]) => v !== null && v !== undefined && v !== "");

export default async function PropertyDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const property = await getProperty(id);
  if (!property) notFound();

  const contactPhone = property.agent_phone || property.advertiser_phone;
  const contactName = property.agent_name || property.advertiser_name;

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2">
          <ImageGallery images={property.images} title={property.title} />

          <div className="mt-8">
            <div className="flex items-start justify-between flex-wrap gap-2">
              <h1 className="text-2xl md:text-3xl font-black text-navy">
                {property.title}
              </h1>
              <span className="bg-navy text-gold text-sm font-black px-4 py-1.5 rounded-full">
                {property.purpose}
              </span>
            </div>
            <p className="text-slate-500 font-medium mt-2">
              {[property.district, property.city, property.region]
                .filter(Boolean)
                .join(" - ")}
            </p>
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

            {property.features && (
              <div className="mt-6">
                <h2 className="font-black text-lg text-navy mb-2">المميزات</h2>
                <p className="text-slate-700 leading-relaxed whitespace-pre-line">
                  {property.features}
                </p>
              </div>
            )}

            <div className="mt-6">
              <h2 className="font-black text-lg text-navy mb-3">
                تفاصيل العقار
              </h2>
              <dl className="grid grid-cols-2 sm:grid-cols-3 gap-4 bg-white rounded-2xl border border-slate-100 p-5 shadow-sm">
                {specRows(property).map(([label, value]) => (
                  <div key={label as string}>
                    <dt className="text-xs font-bold text-slate-400">
                      {label}
                    </dt>
                    <dd className="font-bold text-slate-800">{value}</dd>
                  </div>
                ))}
              </dl>
            </div>

            {property.location_url && (
              <div className="mt-6">
                <a
                  href={property.location_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-block text-navy font-black underline"
                >
                  عرض الموقع على الخريطة
                </a>
              </div>
            )}
          </div>
        </div>

        <aside className="lg:col-span-1">
          <div className="bg-white rounded-2xl border border-slate-100 shadow-md p-5 sticky top-24 flex flex-col gap-5">
            <div>
              <h2 className="font-black text-lg text-navy mb-3">
                معلومات التواصل
              </h2>
              {contactName && (
                <p className="text-slate-700 font-bold mb-1">{contactName}</p>
              )}
              {contactPhone ? (
                <div className="flex flex-col gap-2">
                  <a
                    href={`tel:${contactPhone}`}
                    className="bg-navy text-white font-black rounded-xl py-2.5 text-center hover:bg-slate-800 transition"
                  >
                    اتصل الآن: {contactPhone}
                  </a>
                  <a
                    href={`https://wa.me/${contactPhone.replace(/[^0-9]/g, "")}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="bg-green-600 text-white font-black rounded-xl py-2.5 text-center hover:bg-green-700 transition"
                  >
                    تواصل عبر واتساب
                  </a>
                </div>
              ) : (
                <p className="text-slate-400 text-sm font-bold">
                  لا تتوفر بيانات تواصل مباشرة لهذا العقار
                </p>
              )}
            </div>

            <div className="border-t border-slate-100 pt-5">
              <h2 className="font-black text-lg text-navy mb-3">
                إرسال استفسار
              </h2>
              <InquiryForm propertyId={property.id} />
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
