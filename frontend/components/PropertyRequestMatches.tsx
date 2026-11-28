import Link from "next/link";
import CustomerIdentityBadge from "@/components/CustomerIdentity";
import { MediaSelectionProvider } from "@/components/MediaSelection";
import MatchStatusToggles from "@/components/MatchStatusToggles";
import PropertyImagesCopy from "@/components/PropertyImagesCopy";
import SourceDate, { SeriousBadge } from "@/components/SourceDate";
import WhatsappSendButton from "@/components/WhatsappSendButton";
import type { PropertyDetail, PropertyMatchesResponse } from "@/lib/types";
import CustomerLink from "@/components/CustomerLink";
import EmployeePhoneLinks from "@/components/EmployeePhoneLinks";
import EmployeeRequestBudget from "@/components/EmployeeRequestBudget";
import EmployeeWhatsappState from "@/components/EmployeeWhatsappState";
import type { WhatsappLinkStatus } from "@/lib/api-server";

/** The open requests this listing fits, to send it to each customer from here. */
export default function PropertyRequestMatches({
  property,
  data,
  whatsapp,
}: {
  property: PropertyDetail;
  data: PropertyMatchesResponse;
  /** Whether the platform's WhatsApp window can send, said once above the send buttons. */
  whatsapp: WhatsappLinkStatus;
}) {
  const ended = property.is_active === false;
  const media = { images: property.images, videos: property.videos ?? [] };
  const hasMedia = media.images.length > 0 || media.videos.length > 0;
  // The request's page lists one kind of listing at a time: it opens on this listing's kind,
  // so the listing the employee came from is among what it shows.
  const kindQuery = property.listing_kind === "ad" ? "" : `?kind=${property.listing_kind}`;
  return (
    // Every send button below copies what's chosen in the photo box at the top.
    <MediaSelectionProvider images={media.images} videos={media.videos}>
      <section aria-labelledby="property-matches" className="mt-10">
        <div className="flex items-end justify-between flex-wrap gap-2 mb-4">
          <h2 id="property-matches" className="text-xl font-bold text-navy">
            الطلبات المناسبة لهذا العقار ({data.total})
          </h2>
          {data.sent > 0 && (
            <span className="badge badge-success px-3 py-1">
              تم إرساله لـ {data.sent} {data.sent === 1 ? "عميل" : "عملاء"}
            </span>
          )}
        </div>

        {data.total > data.matches.length && (
          <p className="text-sm font-normal text-slate-500 mb-3">
            معروض أعلى {data.matches.length} طلب توافقًا.
          </p>
        )}

        {!ended && data.matches.some((match) => match.whatsapp_link) && (
          <EmployeeWhatsappState status={whatsapp} className="mb-3" />
        )}

        {!ended && hasMedia && data.matches.length > 0 && (
          <div className="mb-4 max-w-md">
            <PropertyImagesCopy images={media.images} videos={media.videos} />
          </div>
        )}

        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="table-head">
                <th className="p-4">العميل</th>
                <th className="p-4">الطلب</th>
                <th className="p-4">تاريخ الطلب</th>
                <th className="p-4">التوافق</th>
                <th className="p-4">الحالة</th>
                <th className="p-4"></th>
              </tr>
            </thead>
            <tbody>
              {data.matches.map((match) => {
                const req = match.request;
                return (
                  <tr key={match.id} className="border-t border-line align-top">
                    <td className="p-4 font-medium text-slate-800">
                      <CustomerLink customer={req.customer} />
                      <div className="text-xs text-slate-500 font-normal">
                        {req.customer?.phone ? <EmployeePhoneLinks phone={req.customer.phone} /> : "الرقم غير متاح"}
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        <CustomerIdentityBadge
                          identity={req.customer?.identity}
                        />
                        {req.is_serious && <SeriousBadge />}
                      </div>
                    </td>
                    <td className="p-4">
                      <div className="font-medium text-slate-800">
                        {[
                          req.request_type,
                          req.property_category || req.property_type,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </div>
                      <div className="text-xs text-slate-500 font-normal">
                        {[req.district, req.city].filter(Boolean).join(" - ")}
                      </div>
                      {req.price_display && (
                        <div className="text-xs text-slate-500 font-normal">
                          <EmployeeRequestBudget request={req} />
                        </div>
                      )}
                      {req.staff_notes && (
                        <p className="mt-1 max-w-xs whitespace-pre-line rounded bg-gold/10 px-2 py-1 text-xs font-normal text-slate-700 line-clamp-3">
                          {req.staff_notes}
                        </p>
                      )}
                    </td>
                    <td className="p-4 whitespace-nowrap text-slate-600">
                      <SourceDate
                        date={req.requested_at}
                        addedAt={req.created_at}
                      />
                    </td>
                    <td className="p-4">
                      <span className="font-bold text-navy" dir="ltr">
                        {Math.round(match.match_score)}%
                      </span>
                      <div className="mt-1 flex flex-col gap-1 text-xs text-slate-500 font-normal">
                        <span>{match.price_fit}</span>
                        <span>{match.area_fit}</span>
                      </div>
                    </td>
                    <td className="p-4 min-w-40">
                      <MatchStatusToggles
                        key={String(match.is_sent_to_customer)}
                        matchId={match.id}
                        isHandled={match.is_handled}
                        isSentToCustomer={match.is_sent_to_customer}
                        sentAt={match.sent_at}
                        sentByName={match.sent_by_name}
                      />
                    </td>
                    <td className="p-4 min-w-44">
                      <div className="flex flex-col gap-2">
                        {!ended && match.whatsapp_link && (
                          <WhatsappSendButton
                            matchId={match.id}
                            href={match.whatsapp_link}
                            alreadySent={match.is_sent_to_customer}
                          />
                        )}
                        {!ended && !match.whatsapp_link && req.link && (
                          <a
                            href={req.link}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn btn-primary"
                          >
                            {req.link.includes("haraj.com.sa") ? "التواصل عبر حراج" : req.link.includes("dealapp.sa") ? "التواصل عبر ديل أب" : "فتح رابط الطلب"}
                          </a>
                        )}
                        <Link
                          href={`/employee/matches/${req.id}${kindQuery}`}
                          className="btn btn-outline"
                        >
                          صفحة الطلب
                        </Link>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {data.matches.length === 0 && (
                <tr>
                  <td
                    colSpan={6}
                    className="p-10 text-center text-slate-500 font-medium"
                  >
                    لا توجد طلبات مناسبة لهذا العقار حاليًا
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </MediaSelectionProvider>
  );
}
