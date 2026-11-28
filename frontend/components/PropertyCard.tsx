import Image from "next/image";
import Link from "next/link";
import type { PropertyListItem } from "@/lib/types";
import FavoriteButton from "@/components/FavoriteButton";
import PropertyPrice from "@/components/PropertyPrice";

// 377.70 reads better as 377.7, and 1250 as 1,250.
function formatArea(area: string | number): string {
  const value = Number(area);
  return Number.isFinite(value) ? value.toLocaleString("en-US", { maximumFractionDigits: 2 }) : String(area);
}

export default function PropertyCard({
  property,
  favorite,
}: {
  property: PropertyListItem;
  favorite?: { loggedIn: boolean; saved: boolean };
}) {
  const specs = [
    property.rooms != null ? `${property.rooms} غرف` : null,
    property.bathrooms != null ? `${property.bathrooms} دورات مياه` : null,
    property.area != null ? `${formatArea(property.area)} م²` : null,
  ].filter(Boolean);

  return (
    <div className="relative flex">
      <Link
        href={`/properties/${property.id}`}
        className="card group overflow-hidden flex flex-col w-full hover:shadow-md transition-shadow"
      >
        <div className="relative w-full aspect-[4/3] bg-slate-100 overflow-hidden">
          {property.main_image ? (
            <Image
              src={property.main_image}
              alt={property.title}
              fill
              sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, (max-width: 1280px) 33vw, 25vw"
              className="object-cover group-hover:scale-[1.03] transition-transform duration-300"
            />
          ) : property.has_video ? (
            <div className="w-full h-full flex flex-col items-center justify-center gap-2 bg-navy text-sm text-white">
              <span className="flex h-12 w-12 items-center justify-center rounded-full bg-gold text-navy" aria-hidden="true">
                <svg viewBox="0 0 24 24" className="h-6 w-6" fill="currentColor">
                  <path d="M8 5v14l11-7z" />
                </svg>
              </span>
              فيديو للعقار
            </div>
          ) : (
            <div className="w-full h-full flex items-center justify-center text-sm text-slate-500">
              لا توجد صورة
            </div>
          )}
          <span className="absolute top-3 right-3 bg-white text-navy text-xs font-medium px-2.5 py-1 rounded-md shadow-sm">
            {property.purpose}
          </span>
          {property.is_agency_property && (
            <span className="absolute bottom-3 right-3 bg-navy text-gold text-xs font-medium px-2.5 py-1 rounded-md">
              من عقاراتنا
            </span>
          )}
        </div>

        <div className="p-4 flex flex-col gap-1.5 flex-1">
          <p className="text-lg font-bold text-navy">
            <PropertyPrice price={property.price_display} period={property.price_period} />
          </p>
          <h3 className="font-medium text-slate-800 line-clamp-1">{property.title}</h3>
          <p className="text-sm text-slate-500 line-clamp-1">
            {[property.district, property.city].filter(Boolean).join("، ")}
          </p>
          {specs.length > 0 && (
            <p className="mt-auto pt-3 text-xs text-slate-600 border-t border-line flex flex-wrap gap-x-3 gap-y-1">
              {specs.map((spec) => (
                <span key={spec}>{spec}</span>
              ))}
            </p>
          )}
        </div>
      </Link>
      {/* Beside the link rather than inside it: a button can't sit inside an <a>. */}
      {favorite && (
        <div className="absolute top-2 left-2">
          <FavoriteButton propertyId={property.id} saved={favorite.saved} loggedIn={favorite.loggedIn} />
        </div>
      )}
    </div>
  );
}
