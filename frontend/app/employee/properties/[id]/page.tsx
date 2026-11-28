import PullAdvertiserPhoneButton from "@/components/PullAdvertiserPhoneButton";
import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { PropertyDetail, PropertyMatchesResponse } from "@/lib/types";
import CustomerLink from "@/components/CustomerLink";
import ImageGallery from "@/components/ImageGallery";
import PropertyVideos from "@/components/PropertyVideos";
import PropertyPrice from "@/components/PropertyPrice";
import PropertyRequestMatches from "@/components/PropertyRequestMatches";
import { sourceDateText } from "@/components/SourceDate";
import MarketPriceNote from "@/components/MarketPriceNote";
import ValuationDistrictExtras from "@/components/ValuationDistrictExtras";

export const dynamic = "force-dynamic";

const OWNER_LABEL = "مالك العقار";

const specRows = (property: PropertyDetail) =>
  [
    ["تاريخ العرض", sourceDateText(property.listed_at, property.created_at)],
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
    [OWNER_LABEL, property.owner?.name],
    ["جوال المالك", property.owner?.phone],
    ["اسم المعلن", property.advertiser_name],
    ["جوال المعلن", property.advertiser_phone],
    ["اسم الشخص المسؤول", property.agent_name],
    ["جوال الشخص المسؤول", property.agent_phone],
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

  const sourceLink = property.link?.startsWith("http") ? property.link : null;
  const matches = await employeeFetch<PropertyMatchesResponse>(`/employee/properties/${id}/matches/`);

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
          </div>
        </div>

        <aside className="lg:col-span-1">
          <div className="card p-5">
            <h2 className="font-bold text-lg text-navy mb-3">تفاصيل العقار</h2>
            <dl className="grid grid-cols-1 gap-3">
              {specRows(property).map(([label, value]) => (
                <div key={label as string} className="flex justify-between border-b border-slate-50 pb-2">
                  <dt className="text-xs font-medium text-slate-500">{label}</dt>
                  <dd dir="auto" className="font-medium text-slate-800 text-sm">
                    {label === OWNER_LABEL ? <CustomerLink customer={property.owner} /> : value}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </aside>
      </div>

      <PropertyRequestMatches property={property} data={matches} />
    </div>
  );
}
