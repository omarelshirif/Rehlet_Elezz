import { apiGet, ApiError } from "@/lib/api";
import type { PublicPropertyDetail } from "@/lib/types";
import { getFavoriteIds } from "@/lib/api-server";
import FavoriteButton from "@/components/FavoriteButton";
import ImageGallery from "@/components/ImageGallery";
import PropertyVideos from "@/components/PropertyVideos";
import InquiryForm from "@/components/InquiryForm";
import { notFound } from "next/navigation";
import PropertyPrice from "@/components/PropertyPrice";

export const dynamic = "force-dynamic";

async function getProperty(id: string): Promise<PublicPropertyDetail | null> {
  try {
    return await apiGet<PublicPropertyDetail>(`/properties/${id}/`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

const specRows = (property: PublicPropertyDetail) =>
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
  const favoriteIds = await getFavoriteIds();

  const contactPhone = property.contact_phone;
  const contactName = property.contact_name;

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2">
          <ImageGallery images={property.images} videos={property.videos} title={property.title} />
          <PropertyVideos videos={property.videos} />

          <div className="mt-8">
            <div className="flex items-start justify-between flex-wrap gap-2">
              <h1 className="text-2xl md:text-3xl font-bold text-navy">
                {property.title}
              </h1>
              <div className="flex items-center gap-3">
                <FavoriteButton
                  propertyId={property.id}
                  saved={favoriteIds?.includes(property.id) ?? false}
                  loggedIn={favoriteIds !== null}
                />
                <span className="bg-navy text-gold text-sm font-bold px-4 py-1.5 rounded-full">
                  {property.purpose}
                </span>
              </div>
            </div>
            <p className="text-slate-500 font-normal mt-2">
              {[property.district, property.city, property.region]
                .filter(Boolean)
                .join(" - ")}
            </p>
            <p className="text-2xl font-bold text-navy mt-4">
              <PropertyPrice price={property.price_display} period={property.price_period} />
            </p>

            {property.description && (
              <div className="mt-6">
                <h2 className="font-bold text-lg text-navy mb-2">الوصف</h2>
                <p className="text-slate-700 leading-relaxed whitespace-pre-line">
                  {property.description}
                </p>
              </div>
            )}

            {property.features && (
              <div className="mt-6">
                <h2 className="font-bold text-lg text-navy mb-2">المميزات</h2>
                <p className="text-slate-700 leading-relaxed whitespace-pre-line">
                  {property.features}
                </p>
              </div>
            )}

            <div className="mt-6">
              <h2 className="font-bold text-lg text-navy mb-3">
                تفاصيل العقار
              </h2>
              <dl className="grid grid-cols-2 sm:grid-cols-3 gap-4 bg-white rounded-xl border border-line p-5 shadow-sm">
                {specRows(property).map(([label, value]) => (
                  <div key={label as string}>
                    <dt className="text-xs font-medium text-slate-500">
                      {label}
                    </dt>
                    <dd className="font-medium text-slate-800">{value}</dd>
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
                  className="inline-block text-navy font-bold underline"
                >
                  عرض الموقع على الخريطة
                </a>
              </div>
            )}
          </div>
        </div>

        <aside className="lg:col-span-1">
          <div className="bg-white rounded-xl border border-line shadow-sm p-5 sticky top-24 flex flex-col gap-5">
            {contactPhone && (
              <div>
                <h2 className="font-bold text-lg text-navy mb-3">
                  معلومات التواصل
                </h2>
                {contactName && (
                  <p className="text-slate-700 font-medium mb-1">{contactName}</p>
                )}
                <div className="flex flex-col gap-2">
                  <a
                    href={`tel:${contactPhone}`}
                    className="bg-navy text-white font-bold rounded-lg py-2.5 text-center hover:bg-slate-800 transition"
                  >
                    اتصل الآن: <span dir="ltr">{contactPhone}</span>
                  </a>
                  <a
                    href={`https://wa.me/${contactPhone.replace(/[^0-9]/g, "")}?text=${encodeURIComponent(
                      `السلام عليكم، أستفسر عن العقار رقم ${property.id}: ${property.title}`
                    )}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="bg-green-600 text-white font-bold rounded-lg py-2.5 text-center hover:bg-green-700 transition"
                  >
                    تواصل عبر واتساب
                  </a>
                </div>
              </div>
            )}

            <div className={contactPhone ? "border-t border-line pt-5" : undefined}>
              <h2 className="font-bold text-lg text-navy mb-1">
                للاستفسار عن هذا العقار
              </h2>
              <p className="text-slate-500 text-sm font-normal mb-3">
                أرسل بياناتك وسيتواصل معك فريقنا
              </p>
              <InquiryForm propertyId={property.id} />
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
