import { cache, type ReactNode } from "react";
import type { Metadata } from "next";
import PullAdvertiserPhoneButton from "@/components/PullAdvertiserPhoneButton";
import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError, getWhatsappStatus } from "@/lib/api-server";
import type { PropertyDetail, PropertyMatchesResponse } from "@/lib/types";
import CustomerLink from "@/components/CustomerLink";
import EmployeePhoneLinks from "@/components/EmployeePhoneLinks";
import EmployeePropertyInquiries from "@/components/EmployeePropertyInquiries";
import ImageGallery from "@/components/ImageGallery";
import PropertyVideos from "@/components/PropertyVideos";
import PropertyPrice from "@/components/PropertyPrice";
import PropertyRequestMatches from "@/components/PropertyRequestMatches";
import { formatDate, sourceDateText } from "@/components/SourceDate";
import MarketPriceNote from "@/components/MarketPriceNote";
import ValuationDistrictExtras from "@/components/ValuationDistrictExtras";

export const dynamic = "force-dynamic";

const KIND_LABELS: Record<PropertyDetail["listing_kind"], string> = {
  ad: "إعلان عام",
  owner: "عقار مالك",
  broker: "عقار وسيط",
};

// Asked once per page view, though both the tab's title and the page read it.
const loadProperty = cache((id: string) => employeeFetch<PropertyDetail>(`/employee/properties/${id}/`));

type PageProps = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  try {
    return { title: (await loadProperty((await params).id)).title || "عقار" };
  } catch {
    // The page itself answers a missing listing or an ended session.
    return { title: "عقار" };
  }
}

/** A number to call or message, or nothing when the listing has none. */
const phone = (value: string | null | undefined): ReactNode => (value ? <EmployeePhoneLinks phone={value} /> : null);

/** The listing's facts as label and value, the empty ones left out. */
function specRows(property: PropertyDetail): [string, ReactNode][] {
  const rows: [string, ReactNode][] = [
    ["تاريخ العرض", sourceDateText(property.listed_at, property.created_at)],
    ["نوع القائمة", KIND_LABELS[property.listing_kind]],
    ["المصدر", property.source],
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
    [
      "الموقع",
      property.location_url?.startsWith("http") ? (
        <a href={property.location_url} target="_blank" rel="noopener noreferrer" className="text-navy underline">
          فتح على الخريطة
        </a>
      ) : null,
    ],
    ["رقم الرخصة", property.license_number],
    ["رقم المخطط", property.plan_number],
    ["حالة الإعلان", property.status],
    ["انتهى عند المصدر", property.source_ended_at ? formatDate(property.source_ended_at) : null],
    ["نسبتنا من السعي", property.commission_share ? `${property.commission_share}%` : null],
    ["مالك العقار", property.owner ? <CustomerLink customer={property.owner} /> : null],
    ["جوال المالك", phone(property.owner?.phone)],
    ["اسم المعلن", property.advertiser_name],
    ["جوال المعلن", phone(property.advertiser_phone)],
    ["اسم الشخص المسؤول", property.agent_name],
    ["جوال الشخص المسؤول", phone(property.agent_phone)],
  ];
  return rows.filter(([, value]) => value !== null && value !== undefined && value !== "");
}

export default async function EmployeePropertyDetailPage({ params }: PageProps) {
  const { id } = await params;
  let property: PropertyDetail;
  try {
    property = await loadProperty(id);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }

  const sourceLink = property.link?.startsWith("http") ? property.link : null;
  const [matches, whatsapp] = await Promise.all([
    employeeFetch<PropertyMatchesResponse>(`/employee/properties/${id}/matches/`),
    getWhatsappStatus(),
  ]);

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2">
          <ImageGallery images={property.images} videos={property.videos} title={property.title} />
          <PropertyVideos videos={property.videos} />

          <div className="mt-8">
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <h1 className="text-2xl md:text-3xl font-bold text-navy">
                {property.title}
              </h1>
              <div className="flex items-center gap-2 flex-wrap">
                {property.external_id?.startsWith("haraj-") && !property.advertiser_phone && (
                  <PullAdvertiserPhoneButton propertyId={property.id} />
                )}
                {sourceLink && (
                  <a
                    href={sourceLink}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="px-4 py-2 rounded-lg font-medium border-2 border-navy text-navy hover:bg-slate-100 transition"
                  >
                    فتح الإعلان الأصلي
                  </a>
                )}
                <Link
                  href={`/employee/properties/${property.id}/edit`}
                  className="btn btn-primary btn-sm"
                >
                  تعديل
                </Link>
              </div>
            </div>
            {property.manager_name && (
              <p className="text-slate-500 text-sm font-medium mt-1">
                الموظف المسؤول: {property.manager_name}
              </p>
            )}
            {property.is_active === false && (
              <p className="bg-red-50 text-red-600 text-sm font-medium rounded-lg px-3 py-2 mt-2">
                انتهى هذا الإعلان عند المصدر، ولم يعد ظاهرًا لزوار الموقع.
              </p>
            )}
            {(property.same_advert?.length ?? 0) > 0 && (
              <p className="bg-slate-100 text-slate-700 text-sm font-medium rounded-lg px-3 py-2 mt-2">
                {property.duplicate_of
                  ? "نفس الإعلان مسحوب من مصدر آخر برقم الترخيص نفسه، وهذه النسخة مخفية عن الزوار والتوافقات حتى لا يتكرر العقار. النسخ الأخرى: "
                  : "نفس الإعلان مسحوب من مصادر أخرى برقم الترخيص نفسه، ويظهر مرة واحدة من هذه النسخة. النسخ الأخرى: "}
                {property.same_advert?.map((copy, index) => (
                  <span key={copy.id}>
                    {index > 0 && "، "}
                    <Link href={`/employee/properties/${copy.id}`} className="text-navy underline">
                      {copy.source}
                      {copy.is_shown && " (المعروضة)"}
                      {!copy.is_active && " (منتهٍ)"}
                    </Link>
                  </span>
                ))}
              </p>
            )}
            <p className="page-title mt-4">
              <PropertyPrice price={property.price_display} period={property.price_period} />
            </p>
            <div className="mt-2">
              <MarketPriceNote market={property.market} />
            </div>
            <ValuationDistrictExtras market={property.district_market} />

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
          </div>
        </div>

        <aside className="lg:col-span-1">
          <div className="card p-5">
            <h2 className="font-bold text-lg text-navy mb-3">تفاصيل العقار</h2>
            <dl className="grid grid-cols-1 gap-3">
              {specRows(property).map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3 border-b border-slate-50 pb-2">
                  <dt className="text-xs font-medium text-slate-500">{label}</dt>
                  <dd dir="auto" className="font-medium text-slate-800 text-sm">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </aside>
      </div>

      <EmployeePropertyInquiries
        propertyId={property.id}
        inquiries={property.inquiries}
        count={property.inquiries_count}
      />

      <PropertyRequestMatches property={property} data={matches} whatsapp={whatsapp} />
    </div>
  );
}
