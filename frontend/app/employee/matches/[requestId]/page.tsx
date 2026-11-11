import Link from "next/link";
import Image from "next/image";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { RequestMatchesResponse } from "@/lib/types";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import MatchStatusToggles from "@/components/MatchStatusToggles";
import PropertyImagesCopy from "@/components/PropertyImagesCopy";
import PropertyPrice from "@/components/PropertyPrice";
import SortSelect from "@/components/SortSelect";
import SourceDate, { SeriousBadge } from "@/components/SourceDate";
import { hrefWith } from "@/lib/list-params";
import WhatsappQueue from "@/components/WhatsappQueue";
import WhatsappSendButton from "@/components/WhatsappSendButton";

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

export default async function RequestMatchesPage({
  params,
  searchParams,
}: {
  params: Promise<{ requestId: string }>;
  searchParams: Promise<{ show?: string; sort?: string }>;
}) {
  const { requestId } = await params;
  const { show, sort: sortParam } = await searchParams;
  const showAll = show === "all";
  const sort: string = SORT_OPTIONS.find((option) => option.value === sortParam)?.value ?? DEFAULT_SORT;
  const keep = { show: showAll ? "all" : undefined, sort: sort === DEFAULT_SORT ? undefined : sort };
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
  // Best first whatever the page is sorted by; ended listings and ones already sent are left out.
  const readyToSend = data.matches.toSorted((a, b) => b.match_score - a.match_score).flatMap((match) =>
    match.whatsapp_link && match.property.is_active !== false && !match.is_sent_to_customer
      ? [
          {
            matchId: match.id,
            title: match.property.title,
            score: match.match_score,
            href: match.whatsapp_link,
            images: match.property_images,
          },
        ]
      : []
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6 bg-white rounded-xl shadow-sm border border-line p-6">
        <h1 className="text-2xl font-bold text-navy mb-1">
          طلب: {req.customer?.name}
        </h1>
        <div className="text-slate-500 font-normal">
          {req.customer ? (
            <CustomerPhoneEditor customerId={req.customer.id} initialPhone={req.customer.phone} />
          ) : (
            "الرقم غير متاح"
          )}
          {!req.customer?.phone && req.link && (
            <a
              href={req.link}
              target="_blank"
              rel="noopener noreferrer"
              className="text-navy font-medium underline ms-2"
            >
              فتح الطلب على ديل أب
            </a>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-4 text-sm font-medium">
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
        </div>
      </div>

      <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
        <h2 className="text-xl font-bold text-navy">
          العقارات المتوافقة ({data.total_matches})
          {data.total_matches > data.matches.length && (
            <span className="text-sm font-medium text-slate-500">
              {" "}
              {sort === DEFAULT_SORT
                ? `· الأفضل ${data.matches.length} من حيث التوافق`
                : `· أول ${data.matches.length} حسب الترتيب المختار`}
            </span>
          )}
        </h2>
        {data.matches.length > 1 && <SortSelect options={SORT_OPTIONS} sort={sort} keep={keep} />}
      </div>

      {data.hidden_matches > 0 && (
        <p className="text-sm font-normal text-slate-500 mb-4">
          {showAll
            ? `يشمل ${data.hidden_matches} توافق ضعيف. `
            : `تم إخفاء ${data.hidden_matches} توافق ضعيف، أغلبها أعلى من الميزانية بكثير. `}
          <Link
            href={`/employee/matches/${requestId}${hrefWith({ ...keep, show: showAll ? undefined : "all" })}`}
            className="text-navy font-medium underline"
          >
            {showAll ? "إخفاء الضعيفة" : "عرض الكل"}
          </Link>
        </p>
      )}

      <WhatsappQueue key={readyToSend.map((item) => item.matchId).join()} items={readyToSend} />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {data.matches.map((match) => (
          <div
            key={match.id}
            className="bg-white rounded-xl shadow-sm border border-line overflow-hidden flex flex-col"
          >
            <div className="relative w-full aspect-[4/3] bg-slate-200">
              {match.property.main_image ? (
                <Image
                  src={match.property.main_image}
                  alt={match.property.title}
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  className="object-cover"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-slate-400 font-medium">
                  لا توجد صورة
                </div>
              )}
              <span className="absolute top-3 right-3 bg-navy text-gold text-xs font-bold px-3 py-1 rounded-full">
                توافق {Math.round(match.match_score)}%
              </span>
            </div>
            <div className="p-4 flex flex-col gap-2 flex-1">
              <h3 className="font-bold text-slate-900 line-clamp-1">
                {match.property.title}
              </h3>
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
              />

              <div className="mt-auto pt-3 flex flex-col gap-2">
                <Link
                  href={`/employee/properties/${match.property.id}`}
                  className="text-center border border-line rounded-lg py-2 font-medium text-navy hover:bg-slate-50 transition"
                >
                  عرض العقار
                </Link>
                {match.property.is_active !== false && match.whatsapp_link && match.property_images.length > 0 && (
                  <PropertyImagesCopy images={match.property_images} />
                )}
                {match.property.is_active !== false && match.whatsapp_link && (
                  <WhatsappSendButton
                    matchId={match.id}
                    href={match.whatsapp_link}
                    alreadySent={match.is_sent_to_customer}
                  />
                )}
                {match.property.is_active !== false && !match.whatsapp_link && req.link && (
                  <a
                    href={req.link}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-center bg-navy text-white rounded-lg py-2 font-bold hover:bg-slate-800 transition"
                  >
                    التواصل عبر ديل أب
                  </a>
                )}
              </div>
            </div>
          </div>
        ))}
        {data.matches.length === 0 && (
          <div className="col-span-full text-center text-slate-400 font-medium py-16">
            لا توجد عقارات متوافقة مع هذا الطلب حالياً
          </div>
        )}
      </div>
    </div>
  );
}
