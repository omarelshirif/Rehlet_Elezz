import Image from "next/image";
import Link from "next/link";
import PropertyPrice from "@/components/PropertyPrice";
import SourceDate from "@/components/SourceDate";
import type { EmployeePropertyRow } from "@/lib/types";

const number = (value: number): string => value.toLocaleString("en-US");

/** "الصور 12", and how many of them are hidden as adverts when some are. Nothing when the API
 * answering doesn't count them. Worded as name then number, which reads right for any count. */
function photosText(property: EmployeePropertyRow): string | null {
  if (property.image_count === undefined) return null;
  if (property.image_count === 0) return "بلا صور";
  const hidden = property.advert_image_count ?? 0;
  return `الصور ${number(property.image_count)}${hidden > 0 ? ` (منها ${number(hidden)} مخفية كإعلان)` : ""}`;
}

/** One listing in the staff's list: what it is, and where the work on it stands (whose it is,
 * who is in charge, its photos, and how many open requests it fits). */
export default function EmployeePropertyCard({ property }: { property: EmployeePropertyRow }) {
  const size = [
    property.area ? `${property.area} م²` : null,
    property.rooms ? `الغرف ${property.rooms}` : null,
  ].filter(Boolean);
  const facts = [photosText(property), property.source, property.advertiser_name].filter(Boolean);
  const fits = property.open_requests ?? 0;

  return (
    <Link href={`/employee/properties/${property.id}`} className="card flex flex-col overflow-hidden hover:shadow-md transition">
      <div className="relative w-full aspect-[4/3] bg-slate-200">
        {property.main_image ? (
          <Image
            src={property.main_image}
            alt={property.title}
            fill
            sizes="(max-width: 768px) 100vw, 25vw"
            className="object-cover"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-slate-500 font-medium">
            لا توجد صورة
          </div>
        )}
        {property.is_agency_property && <span className="badge badge-gold absolute top-3 start-3 px-3 py-1">من عقاراتنا</span>}
      </div>
      <div className="flex flex-1 flex-col p-4">
        <h3 className="font-bold text-slate-900 line-clamp-1">{property.title}</h3>
        {(property.is_active === false || property.duplicate_of != null) && (
          <p className="mt-1 flex flex-wrap gap-1">
            {property.is_active === false && <span className="badge badge-danger">انتهى عند المصدر</span>}
            {property.duplicate_of != null && <span className="badge badge-neutral">مكرر من مصدر آخر</span>}
          </p>
        )}
        <p className="text-sm text-slate-500 font-normal">
          {[property.district, property.city].filter(Boolean).join(" - ")}
          {size.length > 0 && ` · ${size.join(" · ")}`}
        </p>
        <p className="text-xs text-slate-500 font-normal mt-1">
          تاريخ العرض: <SourceDate date={property.listed_at} addedAt={property.created_at} />
        </p>
        <p className="text-navy font-bold mt-2">
          <PropertyPrice price={property.price_display} period={property.price_period} />
        </p>
        {property.listing_kind === "broker" && property.commission_share ? (
          <p className="text-xs font-bold text-gold-deep mt-1">نسبتنا من السعي {property.commission_share}%</p>
        ) : null}
        {facts.length > 0 && <p className="mt-2 text-xs text-slate-500 line-clamp-1">{facts.join(" · ")}</p>}
        {/* Absent from an older API, and then nothing is said rather than "nobody" and "none". */}
        {property.open_requests !== undefined && (
          <div className="mt-auto pt-3">
            <p className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-2 text-xs">
              <span className={property.manager_name ? "font-medium text-slate-700" : "text-slate-500"}>
                {property.manager_name ? `المسؤول: ${property.manager_name}` : "غير مسند"}
              </span>
              <span className={fits > 0 ? "badge badge-gold-soft" : "text-slate-500"}>
                {fits > 0 ? `طلبات مفتوحة تناسبه: ${number(fits)}` : "لا طلبات مفتوحة تناسبه"}
              </span>
            </p>
          </div>
        )}
      </div>
    </Link>
  );
}
