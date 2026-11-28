import Image from "next/image";
import Link from "next/link";
import { BATHROOMS, ROOMS, counted, formatArea, formatNumber, pricePerMetre } from "@/app/(public)/_lib/format";
import type { PropertyListItem } from "@/lib/types";
import FavoriteButton, { RemoveFavoriteButton } from "@/components/FavoriteButton";
import PropertyPrice from "@/components/PropertyPrice";
import { formatDate } from "@/components/SourceDate";
import VideoTile from "@/components/VideoTile";

const PHOTO_MARK = "inline-flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-xs font-medium text-white";
// What the sources leave on a listing whose purpose they didn't say: not worth a label.
const UNSAID_PURPOSE = "غير محدد";

export default function PropertyCard({
  property,
  favorite,
}: {
  property: PropertyListItem;
  favorite?: { loggedIn: boolean; saved: boolean };
}) {
  // Sources send 0 for "not said": a home with no rooms is not worth a line.
  const specs = [
    property.rooms ? counted(property.rooms, ROOMS) : null,
    property.bathrooms ? counted(property.bathrooms, BATHROOMS) : null,
    property.area != null ? `${formatArea(property.area)} م²` : null,
  ].filter(Boolean);
  const perMetre = pricePerMetre(property.price_display, property.area, property.purpose);
  // Titles are often as general as "فيلا للبيع في الرياض", so the kind and the place get their own line.
  const place = [property.district, property.city].filter(Boolean).join("، ");
  // The date the "تاريخ العرض" filter goes by: the source's own, or the day the listing was added.
  const shownSince = property.listed_at ?? property.created_at;
  // A saved listing stays in the favourites after its advert ends, so the list doesn't seem to
  // have lost it. Its page is gone, though: the card says so and leads nowhere.
  const ended = property.is_active === false;
  const photos = property.photo_count ?? 0;
  const purpose = property.purpose === UNSAID_PURPOSE ? null : property.purpose;

  const content = (
    <>
      <div className="relative w-full aspect-[4/3] bg-slate-100 overflow-hidden">
        {property.main_image ? (
          <Image
            src={property.main_image}
            alt={property.title}
            fill
            sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, (max-width: 1280px) 33vw, 25vw"
            className={`object-cover ${
              ended ? "grayscale opacity-60" : "group-hover:scale-[1.03] transition-transform duration-300"
            }`}
          />
        ) : property.has_video ? (
          <VideoTile />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-sm text-slate-500">
            لا توجد صورة
          </div>
        )}
        {ended ? (
          <span className="badge badge-danger-solid absolute top-3 start-3 px-2.5 py-1">انتهى الإعلان</span>
        ) : (
          purpose && (
            <span className="absolute top-3 start-3 bg-white text-navy text-xs font-medium px-2.5 py-1 rounded-md shadow-sm">
              {purpose}
            </span>
          )
        )}
        {property.is_agency_property && (
          <span className="absolute bottom-3 start-3 bg-navy text-gold text-xs font-medium px-2.5 py-1 rounded-md">
            من عقاراتنا
          </span>
        )}
        <span className="absolute bottom-3 end-3 flex gap-1.5">
          {/* Beside a photo only: without one, the tile above already says there is a video. */}
          {property.has_video && property.main_image && (
            <span className={PHOTO_MARK}>
              <svg viewBox="0 0 24 24" aria-hidden="true" className="size-3" fill="currentColor">
                <path d="M8 5v14l11-7z" />
              </svg>
              فيديو
            </span>
          )}
          {photos > 1 && (
            <span className={PHOTO_MARK}>
              <svg viewBox="0 0 24 24" aria-hidden="true" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M4 8h3l1.5-2h7L17 8h3v11H4z" />
                <circle cx="12" cy="13" r="3.2" />
              </svg>
              <span className="sr-only">عدد الصور:</span>
              {formatNumber(photos)}
            </span>
          )}
        </span>
      </div>

      <div className="p-4 flex flex-col gap-1.5 flex-1">
        <p className="text-lg font-bold text-navy">
          <PropertyPrice price={property.price_display} period={property.price_period} />
        </p>
        {perMetre !== null && (
          <p className="text-xs text-slate-500 -mt-1">{formatNumber(perMetre)} ريال للمتر</p>
        )}
        <h3 className="font-medium text-slate-800 line-clamp-1">{property.title}</h3>
        <p className="text-sm text-slate-500 line-clamp-1">
          {[property.property_type, place].filter(Boolean).join(" · ")}
        </p>
        <div className="mt-auto pt-3 border-t border-line text-xs">
          {specs.length > 0 && (
            <p className="text-slate-600 flex flex-wrap gap-x-3 gap-y-1">
              {specs.map((spec) => (
                <span key={spec}>{spec}</span>
              ))}
            </p>
          )}
          <p className="text-slate-500">
            تاريخ العرض: <time dateTime={shownSince}>{formatDate(shownSince)}</time>
          </p>
        </div>
        {ended && favorite && <RemoveFavoriteButton propertyId={property.id} />}
      </div>
    </>
  );

  if (ended) return <div className="card overflow-hidden flex flex-col w-full">{content}</div>;

  return (
    <div className="relative flex">
      <Link
        href={`/properties/${property.id}`}
        className="card group overflow-hidden flex flex-col w-full hover:shadow-md transition-shadow"
      >
        {content}
      </Link>
      {/* Beside the link rather than inside it: a button can't sit inside an <a>. */}
      {favorite && (
        <div className="absolute top-2 end-2">
          <FavoriteButton propertyId={property.id} saved={favorite.saved} loggedIn={favorite.loggedIn} />
        </div>
      )}
    </div>
  );
}
