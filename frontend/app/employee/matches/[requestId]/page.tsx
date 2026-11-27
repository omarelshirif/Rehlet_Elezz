import DeleteRequestButton from "@/components/DeleteRequestButton";
import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { RequestMatchesResponse } from "@/lib/types";
import CustomerLink from "@/components/CustomerLink";
import CustomerIdentityBadge from "@/components/CustomerIdentity";
import CardPhotos from "@/components/CardPhotos";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import { phoneSourceOf } from "@/lib/phone-source";
import MatchStatusToggles from "@/components/MatchStatusToggles";
import { MediaSelectionProvider } from "@/components/MediaSelection";
import PropertyImagesCopy from "@/components/PropertyImagesCopy";
import PropertyPrice from "@/components/PropertyPrice";
import SortSelect from "@/components/SortSelect";
import SourceDate, { SeriousBadge } from "@/components/SourceDate";
import { hrefWith } from "@/lib/list-params";
import WhatsappSendButton from "@/components/WhatsappSendButton";
import MarketPriceNote from "@/components/MarketPriceNote";

export const dynamic = "force-dynamic";

const SORT_OPTIONS = [
  { value: "-score", label: "الأعلى توافقًا" },
  { value: "-date", label: "تاريخ العرض: الأحدث" },
  { value: "date", label: "تاريخ العرض: الأقدم" },
  { value: "price", label: "السعر: الأقل أولًا" },
  { value: "-price", label: "السعر: الأعلى أولًا" },
  { value: "-area", label: "المساحة: الأكبر أولًا" },
] as const;
const DEFAULT_SORT = "-score";
// Opened from the owners' or brokers' matches page, it shows only that kind of listing;
// otherwise only public ads, as on the smart matches page.
const KIND_LABELS: Record<string, string> = { owner: "من عقارات الملاك", broker: "من عقارات الوسطاء" };

export default async function RequestMatchesPage({
  params,
  searchParams,
}: {
  params: Promise<{ requestId: string }>;
  searchParams: Promise<{ show?: string; sort?: string; kind?: string; ours?: string }>;
}) {
  const { requestId } = await params;
  const { show, sort: sortParam, kind: kindParam, ours: oursParam } = await searchParams;
  const kind = kindParam && kindParam in KIND_LABELS ? kindParam : undefined;
  const showAll = show === "all";
  const sort: string = SORT_OPTIONS.find((option) => option.value === sortParam)?.value ?? DEFAULT_SORT;
  // Our own listings only; they're never owners' or brokers' listings, so not on those pages.
  const oursOnly = oursParam === "yes" && !kind;
  const keep = {
    kind,
    show: showAll ? "all" : undefined,
    sort: sort === DEFAULT_SORT ? undefined : sort,
    ours: oursOnly ? "yes" : undefined,
  };
  let data: RequestMatchesResponse;
  try {
    data = await employeeFetch<RequestMatchesResponse>(
      `/employee/requests/${requestId}/matches/${hrefWith({ ...keep, sort })}`
    );
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }

  const req = data.property_request;
  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6 bg-white rounded-xl shadow-sm border border-line p-6">
        <h1 className="text-2xl font-bold text-navy mb-1">
          طلب: <CustomerLink customer={req.customer} className="underline underline-offset-4 hover:text-gold-deep" />
        </h1>
        <div className="text-slate-500 font-normal">
          {req.customer ? (
            <CustomerPhoneEditor
              customerId={req.customer.id}
              initialPhone={req.customer.phone}
              pullFromRequestId={phoneSourceOf(req.link) ? req.id : undefined}
              pullSource={phoneSourceOf(req.link)}
            />
          ) : (
            "الرقم غير متاح"
          )}
          {req.link?.startsWith("http") && (
            <a
              href={req.link}
              target="_blank"
              rel="noopener noreferrer"
              className="text-navy font-medium underline ms-2"
            >
              {req.link.includes("dealapp.sa") ? "فتح الطلب على ديل أب" : "فتح رابط الطلب"}
            </a>
          )}
          <Link href={`/employee/requests/${req.id}/edit`} className="text-navy font-medium underline ms-3">
            تعديل الطلب
          </Link>
          <span className="ms-3">
            <DeleteRequestButton
              requestId={req.id}
              permanent={!req.external_id}
              afterDelete="/employee/matches"
              className="text-red-600 font-medium underline whitespace-nowrap"
            />
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-4 text-sm font-medium">
          <CustomerIdentityBadge identity={req.customer?.identity} />
          {req.is_serious && <SeriousBadge />}
          <span className="bg-slate-100 rounded-full px-3 py-1">
            {req.request_type}
          </span>
          <span className="bg-slate-100 rounded-full px-3 py-1">
            تاريخ الطلب: <SourceDate date={req.requested_at} addedAt={req.created_at} />
          </span>
          <span className="bg-slate-100 rounded-full px-3 py-1">
            {req.property_category || req.property_type}
          </span>
          <span className="bg-slate-100 rounded-full px-3 py-1">
            {[req.district, req.city].filter(Boolean).join(" - ")}
          </span>
          {req.price_display && (
            <span className="bg-slate-100 rounded-full px-3 py-1">
              {req.price_display}
            </span>
          )}
          {req.area && <span className="bg-slate-100 rounded-full px-3 py-1">المساحة: {req.area}</span>}
          {req.min_rooms != null && <span className="bg-slate-100 rounded-full px-3 py-1">غرف: {req.min_rooms}+</span>}
          {req.min_bathrooms != null && (
            <span className="bg-slate-100 rounded-full px-3 py-1">دورات مياه: {req.min_bathrooms}+</span>
          )}
          {req.min_livings != null && <span className="bg-slate-100 rounded-full px-3 py-1">صالات: {req.min_livings}+</span>}
          {req.prefers_new && <span className="bg-slate-100 rounded-full px-3 py-1">يفضّل عقارًا جديدًا</span>}
        </div>
        {req.customer_note && (
          <div className="mt-4 rounded-lg bg-slate-100 px-4 py-3 text-sm">
            <span className="font-bold text-navy">ملاحظة العميل في الطلب</span>
            <p className="mt-1 whitespace-pre-line font-normal text-slate-700">{req.customer_note}</p>
          </div>
        )}
        {req.staff_notes && (
          <div className="mt-4 rounded-lg bg-gold/10 px-4 py-3 text-sm">
            <div className="flex items-center justify-between gap-2 mb-1">
              <span className="font-bold text-gold-deep">ملاحظات</span>
              <Link href={`/employee/requests/${req.id}/edit`} className="text-xs font-medium text-navy underline">
                تعديل
              </Link>
            </div>
            <p className="whitespace-pre-line font-normal text-slate-700">{req.staff_notes}</p>
          </div>
        )}
      </div>

      <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
        <h2 className="text-xl font-bold text-navy">
          العقارات المتوافقة {kind && KIND_LABELS[kind]}
          {oursOnly && " من عقاراتنا"} ({data.total_matches})
          {data.total_matches > data.matches.length && (
            <span className="text-sm font-medium text-slate-500">
              {" "}
              {sort === DEFAULT_SORT
                ? `· الأفضل ${data.matches.length} من حيث التوافق`
                : `· أول ${data.matches.length} حسب الترتيب المختار`}
            </span>
          )}
        </h2>
        <div className="flex items-center gap-2 flex-wrap">
          {!kind && (oursOnly || (data.our_matches ?? 0) > 0) && (
            <Link
              href={`/employee/matches/${requestId}${hrefWith({ ...keep, ours: oursOnly ? undefined : "yes" })}`}
              aria-pressed={oursOnly}
              className={`rounded-full border px-4 py-2 text-sm font-medium whitespace-nowrap transition ${
                oursOnly ? "border-navy bg-navy text-white" : "border-line bg-white text-slate-700 hover:border-slate-400"
              }`}
            >
              عقاراتنا فقط ({data.our_matches ?? 0})
            </Link>
          )}
          {data.matches.length > 1 && <SortSelect options={SORT_OPTIONS} sort={sort} keep={keep} />}
        </div>
      </div>
      {data.hidden_matches > 0 && (
        <p className="text-sm font-normal text-slate-500 mb-4">
          {showAll
            ? `يشمل ${data.hidden_matches} توافق مخفي عادةً لأنه ضعيف أو عقاره بدون صور (غير الأراضي). `
            : `تم إخفاء ${data.hidden_matches} توافق ضعيف أو عقاره بدون صور (غير الأراضي). `}
          <Link
            href={`/employee/matches/${requestId}${hrefWith({ ...keep, show: showAll ? undefined : "all" })}`}
            className="text-navy font-medium underline"
          >
            {showAll ? "إخفاؤها" : "عرض الكل"}
          </Link>
        </p>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {data.matches.map((match) => (
          <div
            key={match.id}
            className="bg-white rounded-xl shadow-sm border border-line overflow-hidden flex flex-col"
          >
            <div className="relative w-full aspect-[4/3] bg-slate-200">
              {match.property.main_image ? (
                <CardPhotos
                  images={match.property_images}
                  videos={match.property_videos}
                  mainImage={match.property.main_image}
                  title={match.property.title}
                  sizes="(max-width: 768px) 100vw, 33vw"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-slate-500 font-medium">
                  لا توجد صورة
                </div>
              )}
              <span className="absolute top-3 right-3 bg-navy text-gold text-xs font-bold px-3 py-1 rounded-full">
                توافق {Math.round(match.match_score)}%
              </span>
              {match.property.is_agency_property && (
                <span className="absolute top-3 left-3 bg-gold text-navy text-xs font-bold px-3 py-1 rounded-full">
                  من عقاراتنا
                </span>
              )}
            </div>
            <div className="p-4 flex flex-col gap-2 flex-1">
              <h3 className="font-bold text-slate-900 line-clamp-1">
                {match.property.title}
              </h3>
              {(match.property.listing_kind === "owner" || match.property.listing_kind === "broker") && (
                <span className="self-start bg-gold/15 text-gold-deep text-xs font-bold rounded-full px-2 py-1">
                  {match.property.listing_kind === "owner"
                    ? "عقار مالك"
                    : `عقار وسيط${match.property.commission_share ? ` · ${match.property.commission_share}% من السعي` : ""}`}
                </span>
              )}
              {match.property.is_active === false && (
                <span className="self-start bg-red-50 text-red-600 text-xs font-medium rounded-full px-2 py-1">
                  انتهى الإعلان عند المصدر
                </span>
              )}
              <p className="text-sm text-slate-500 font-normal">
                {[match.property.district, match.property.city]
                  .filter(Boolean)
                  .join(" - ")}
              </p>
              <p className="text-xs text-slate-500 font-normal">
                تاريخ العرض:{" "}
                <SourceDate date={match.property.listed_at} addedAt={match.property.created_at} />
              </p>
              <p className="text-navy font-bold">
                <PropertyPrice price={match.property.price_display} period={match.property.price_period} />
              </p>
              <MarketPriceNote market={match.market} />

              <div className="flex flex-wrap gap-2 text-xs font-medium">
                <span className="bg-slate-100 text-slate-600 rounded-full px-2 py-1">
                  {match.price_fit}
                </span>
                <span className="bg-slate-100 text-slate-600 rounded-full px-2 py-1">
                  {match.area_fit}
                </span>
              </div>

              <MatchStatusToggles
                // Starts over when the send button marks the match as sent.
                key={String(match.is_sent_to_customer)}
                matchId={match.id}
                isHandled={match.is_handled}
                isSentToCustomer={match.is_sent_to_customer}
                sentAt={match.sent_at}
                sentByName={match.sent_by_name}
              />

              <div className="mt-auto pt-3 flex flex-col gap-2">
                <Link
                  href={`/employee/properties/${match.property.id}`}
                  className="text-center border border-line rounded-lg py-2 font-medium text-navy hover:bg-slate-50 transition"
                >
                  عرض العقار
                </Link>
                {/* The send button copies whatever is chosen in the photo box above it. */}
                <MediaSelectionProvider images={match.property_images} videos={match.property_videos}>
                  {match.property.is_active !== false &&
                    match.whatsapp_link &&
                    (match.property_images.length > 0 || (match.property_videos?.length ?? 0) > 0) && (
                    <PropertyImagesCopy images={match.property_images} videos={match.property_videos} />
                  )}
                  {match.property.is_active !== false && match.whatsapp_link && (
                    <WhatsappSendButton
                      matchId={match.id}
                      href={match.whatsapp_link}
                      alreadySent={match.is_sent_to_customer}
                    />
                  )}
                </MediaSelectionProvider>
                {match.property.is_active !== false && !match.whatsapp_link && req.link && (
                  <a
                    href={req.link}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-center bg-navy text-white rounded-lg py-2 font-bold hover:bg-slate-800 transition"
                  >
                    {req.link.includes("haraj.com.sa") ? "التواصل عبر حراج" : req.link.includes("dealapp.sa") ? "التواصل عبر ديل أب" : "فتح رابط الطلب"}
                  </a>
                )}
              </div>
            </div>
          </div>
        ))}
        {data.matches.length === 0 && (
          <div className="col-span-full text-center text-slate-500 font-medium py-16">
            لا توجد عقارات متوافقة مع هذا الطلب حالياً
          </div>
        )}
      </div>
    </div>
  );
}
