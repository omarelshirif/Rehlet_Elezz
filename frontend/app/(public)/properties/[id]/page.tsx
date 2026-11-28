import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { apiGet } from "@/lib/api";
import type { Paginated, PropertyListItem, PublicPropertyDetail } from "@/lib/types";
import { getFavoriteIds } from "@/lib/api-server";
import FavoriteButton from "@/components/FavoriteButton";
import ImageGallery from "@/components/ImageGallery";
import PropertyCard from "@/components/PropertyCard";
import PropertyVideos from "@/components/PropertyVideos";
import InquiryForm from "@/components/InquiryForm";
import PropertyPrice from "@/components/PropertyPrice";
import { formatDate } from "@/components/SourceDate";
import { formatArea, formatNumber, pricePerMetre } from "../../_lib/format";
import EndedListing from "./EndedListing";
import { getListing } from "./listing";

export const dynamic = "force-dynamic";

// WhatsApp's own green, in a shade white text reads on.
const WHATSAPP = "bg-emerald-700 text-white hover:bg-emerald-800";
const SIMILAR_SHOWN = 4;

// What the sources leave on a listing whose purpose they didn't say: not worth a label.
const UNSAID_PURPOSE = "غير محدد";

/** Other listings of the same kind and purpose in the same district; none when that can't be asked. */
async function getSimilar(property: PublicPropertyDetail): Promise<PropertyListItem[]> {
  if (!property.district) return [];
  const params = new URLSearchParams({ district: property.district });
  if (property.purpose) params.set("purpose", property.purpose);
  if (property.property_type) params.set("property_type", property.property_type);
  try {
    const data = await apiGet<Paginated<PropertyListItem>>(`/properties/?${params.toString()}`);
    return data.results.filter((item) => item.id !== property.id).slice(0, SIMILAR_SHOWN);
  } catch {
    return [];
  }
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const listing = await getListing(id).catch(() => null);
  // Kept out of search results: the address no longer shows a home.
  if (listing?.state === "ended") return { title: "إعلان منتهٍ", robots: { index: false } };
  if (listing?.state !== "live") return { title: "عقار غير متاح" };
  const { property } = listing;
  // Titles repeat ("فيلا للبيع في الرياض"); the kind, the purpose and the district tell tabs apart.
  const place = property.district || property.city;
  return {
    title: [property.property_type || property.title, property.purpose, place && `في ${place}`]
      .filter(Boolean)
      .join(" "),
  };
}

/** What is known about the listing; a row the source left empty is not drawn. */
function specRows(property: PublicPropertyDetail): [string, string | number][] {
  const rows: [string, string | number | null | undefined][] = [
    ["نوع العقار", property.property_type],
    ["الغرض", property.purpose === UNSAID_PURPOSE ? null : property.purpose],
    ["المساحة", property.area != null ? `${formatArea(property.area)} م²` : null],
    ["الغرف", property.rooms],
    ["دورات المياه", property.bathrooms],
    ["الصالات", property.livings],
    ["الدور", property.floor],
    ["العمر", property.age],
    ["الواجهة", property.facade],
    ["عرض الشارع", property.street_width ? `${property.street_width} م` : null],
    ["الحي", property.district],
    ["المدينة", property.city],
    ["المنطقة", property.region],
    ["الشارع", property.street],
    ["رقم الرخصة", property.license_number],
    ["رقم المخطط", property.plan_number],
  ];
  return rows.filter((row): row is [string, string | number] => row[1] != null && row[1] !== "");
}

async function SimilarListings({
  property,
  favoriteIds,
}: {
  property: PublicPropertyDetail;
  favoriteIds: number[] | null;
}) {
  const similar = await getSimilar(property);
  if (similar.length === 0) return null;
  return (
    <section className="mt-12">
      <h2 className="font-bold text-lg text-navy mb-4">عقارات مشابهة في {property.district}</h2>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
        {similar.map((item) => (
          <PropertyCard
            key={item.id}
            property={item}
            favorite={{ loggedIn: favoriteIds !== null, saved: favoriteIds?.includes(item.id) ?? false }}
          />
        ))}
      </div>
    </section>
  );
}

export default async function PropertyDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const [listing, favoriteIds] = await Promise.all([getListing(id), getFavoriteIds()]);
  if (listing.state === "ended") return <EndedListing ended={listing.ended} />;
  if (listing.state === "gone") notFound();
  const { property } = listing;

  const contactPhone = property.contact_phone;
  const contactName = property.contact_name;
  const whatsappHref = contactPhone
    ? `https://wa.me/${contactPhone.replace(/[^0-9]/g, "")}?text=${encodeURIComponent(
        `السلام عليكم، أستفسر عن العقار رقم ${property.id}: ${property.title}`
      )}`
    : null;
  const perMetre = pricePerMetre(property.price_display, property.area, property.purpose);
  const shownSince = property.listed_at ?? property.created_at;
  // Listings come from other sites: only a real web address becomes a link.
  const mapUrl = property.location_url && /^https?:\/\//i.test(property.location_url) ? property.location_url : null;

  return (
    <div className="container mx-auto px-4 py-10">
      <Link href="/" className="text-sm font-medium text-slate-500 hover:text-navy">
        → كل العقارات
      </Link>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-10 mt-4">
        <div className="lg:col-span-2">
          <ImageGallery images={property.images} videos={property.videos} title={property.title} />
          <PropertyVideos videos={property.videos} poster={property.images[0]?.url} />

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
                {property.is_agency_property && (
                  <span className="badge badge-gold-soft text-sm px-3 py-1.5">من عقاراتنا</span>
                )}
                {property.purpose && property.purpose !== UNSAID_PURPOSE && (
                  <span className="badge badge-navy text-sm px-4 py-1.5">{property.purpose}</span>
                )}
              </div>
            </div>
            <p className="text-slate-500 font-normal mt-2">
              {[property.district, property.city, property.region]
                .filter(Boolean)
                .join(" - ")}
            </p>
            <p className="page-title mt-4">
              <PropertyPrice price={property.price_display} period={property.price_period} />
            </p>
            {perMetre !== null && (
              <p className="text-sm text-slate-500">{formatNumber(perMetre)} ريال للمتر المربع</p>
            )}
            {/* The number is what a caller can quote, so the office finds the listing at once. */}
            <p className="text-sm text-slate-500 mt-3">
              رقم العقار: <span className="font-medium text-slate-700">{property.id}</span>
              {" · "}
              تاريخ العرض: <time dateTime={shownSince}>{formatDate(shownSince)}</time>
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
              <dl className="card grid grid-cols-2 sm:grid-cols-3 gap-4 p-5">
                {specRows(property).map(([label, value]) => (
                  <div key={label}>
                    <dt className="text-xs font-medium text-slate-500">
                      {label}
                    </dt>
                    <dd className="font-medium text-slate-800">{value}</dd>
                  </div>
                ))}
              </dl>
            </div>

            {mapUrl && (
              <div className="mt-6">
                <a href={mapUrl} target="_blank" rel="noopener noreferrer" className="btn btn-outline">
                  <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M12 21s-7-6.1-7-11.5A7 7 0 0 1 19 9.5C19 14.9 12 21 12 21z" />
                    <circle cx="12" cy="9.5" r="2.5" />
                  </svg>
                  عرض الموقع على الخريطة
                </a>
              </div>
            )}
          </div>
        </div>

        <aside className="lg:col-span-1">
          <div className="card p-5 sticky top-24 flex flex-col gap-5">
            {contactPhone && whatsappHref && (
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
                    className="btn btn-primary"
                  >
                    اتصل الآن: <span dir="ltr">{contactPhone}</span>
                  </a>
                  <a href={whatsappHref} target="_blank" rel="noopener noreferrer" className={`btn ${WHATSAPP}`}>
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

      {/* Not waited for: the listing shows at once, and its neighbours join when they arrive. */}
      <Suspense fallback={null}>
        <SimilarListings property={property} favoriteIds={favoriteIds} />
      </Suspense>

      {/* On a phone the contact card is the last thing on a long page, and calling is why the
          visitor is here: the two buttons stay at the bottom of the screen all the way down. */}
      {contactPhone && whatsappHref && (
        <div className="sticky bottom-0 z-40 -mx-4 mt-8 flex gap-3 border-t border-line bg-white px-4 py-3 lg:hidden">
          <a href={`tel:${contactPhone}`} className="btn btn-primary flex-1">
            اتصال
          </a>
          <a href={whatsappHref} target="_blank" rel="noopener noreferrer" className={`btn flex-1 ${WHATSAPP}`}>
            واتساب
          </a>
        </div>
      )}
    </div>
  );
}
