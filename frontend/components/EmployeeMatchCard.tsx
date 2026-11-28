import Link from "next/link";
import CardPhotos from "@/components/CardPhotos";
import MarketPriceNote from "@/components/MarketPriceNote";
import MatchStatusToggles from "@/components/MatchStatusToggles";
import { MediaSelectionProvider } from "@/components/MediaSelection";
import PropertyImagesCopy from "@/components/PropertyImagesCopy";
import PropertyPrice from "@/components/PropertyPrice";
import SourceDate from "@/components/SourceDate";
import WhatsappSendButton from "@/components/WhatsappSendButton";
import type { PropertyMatch } from "@/lib/types";

function sourceWord(link: string): string {
  if (link.includes("haraj.com.sa")) return "التواصل عبر حراج";
  if (link.includes("dealapp.sa")) return "التواصل عبر ديل أب";
  return "فتح رابط الطلب";
}

/** One listing that fits a request, on the request's matches page. One main action: send it
 * to the customer. The listing's own page opens from its title, and the photos to send with it
 * stay folded until wanted. */
export default function EmployeeMatchCard({
  match,
  requestLink,
  canSend = true,
}: {
  match: PropertyMatch;
  /** The request at its source, for a customer who can be reached only there. */
  requestLink: string | null;
  /** False for a request staff deleted: it is brought back before anything goes to its customer. */
  canSend?: boolean;
}) {
  const { property } = match;
  const videos = match.property_videos ?? [];
  // An advert that ended at its source is not sent either.
  const sendable = canSend && property.is_active !== false;

  return (
    <div className="card overflow-hidden flex flex-col">
      <div className="relative w-full aspect-[4/3] bg-slate-200">
        {property.main_image || videos.length > 0 ? (
          <CardPhotos
            images={match.property_images}
            videos={videos}
            mainImage={property.main_image}
            title={property.title}
            sizes="(max-width: 768px) 100vw, 33vw"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-slate-500 font-medium">
            لا توجد صورة
          </div>
        )}
        <span className="badge badge-navy absolute top-3 start-3 px-3 py-1">
          توافق {Math.round(match.match_score)}%
        </span>
        {property.is_agency_property && (
          <span className="badge badge-gold absolute top-3 end-3 px-3 py-1">
            من عقاراتنا
          </span>
        )}
      </div>
      <div className="p-4 flex flex-col gap-2 flex-1">
        <h3 className="font-bold text-slate-900 line-clamp-1">
          <Link
            href={`/employee/properties/${property.id}`}
            title="فتح صفحة العقار"
            className="underline decoration-slate-300 decoration-2 underline-offset-4 hover:text-gold-deep hover:decoration-gold"
          >
            {property.title}
          </Link>
        </h3>
        {(property.listing_kind === "owner" || property.listing_kind === "broker") && (
          <span className="badge badge-gold-soft self-start py-1">
            {property.listing_kind === "owner"
              ? "عقار مالك"
              : `عقار وسيط${property.commission_share ? ` · ${property.commission_share}% من السعي` : ""}`}
          </span>
        )}
        {property.is_active === false && (
          <span className="badge badge-danger self-start py-1">
            انتهى الإعلان عند المصدر
          </span>
        )}
        <p className="text-sm text-slate-500 font-normal">
          {[property.district, property.city].filter(Boolean).join(" - ")}
        </p>
        <p className="text-xs text-slate-500 font-normal">
          تاريخ العرض: <SourceDate date={property.listed_at} addedAt={property.created_at} />
        </p>
        <p className="text-navy font-bold">
          <PropertyPrice price={property.price_display} period={property.price_period} />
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
          {/* The send button copies whatever is chosen in the photo box above it. */}
          <MediaSelectionProvider images={match.property_images} videos={videos}>
            {sendable && match.whatsapp_link && (match.property_images.length > 0 || videos.length > 0) && (
              <PropertyImagesCopy images={match.property_images} videos={videos} />
            )}
            {sendable && match.whatsapp_link && (
              <WhatsappSendButton
                matchId={match.id}
                href={match.whatsapp_link}
                alreadySent={match.is_sent_to_customer}
              />
            )}
          </MediaSelectionProvider>
          {sendable && !match.whatsapp_link && requestLink && (
            <a href={requestLink} target="_blank" rel="noopener noreferrer" className="btn btn-primary">
              {sourceWord(requestLink)}
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
