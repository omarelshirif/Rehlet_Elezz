import Image from "next/image";
import Link from "next/link";
import type { PropertyListItem } from "@/lib/types";

export default function PropertyCard({ property }: { property: PropertyListItem }) {
  return (
    <Link
      href={`/properties/${property.id}`}
      className="group bg-white rounded-2xl shadow-md hover:shadow-xl transition-all overflow-hidden border border-slate-100 flex flex-col"
    >
      <div className="relative w-full aspect-[4/3] bg-slate-200 overflow-hidden">
        {property.main_image ? (
          <Image
            src={property.main_image}
            alt={property.title}
            fill
            sizes="(max-width: 768px) 100vw, (max-width: 1200px) 50vw, 25vw"
            className="object-cover group-hover:scale-105 transition-transform duration-300"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-slate-400 font-bold">
            لا توجد صورة
          </div>
        )}
        <span className="absolute top-3 right-3 bg-navy text-gold text-xs font-black px-3 py-1 rounded-full shadow">
          {property.purpose}
        </span>
      </div>

      <div className="p-4 flex flex-col gap-2 flex-1">
        <h3 className="font-black text-lg text-slate-900 line-clamp-1">
          {property.title}
        </h3>
        <p className="text-sm text-slate-500 font-medium">
          {[property.district, property.city].filter(Boolean).join(" - ")}
        </p>

        <div className="flex items-center gap-3 text-xs text-slate-600 font-bold mt-1">
          {property.rooms != null && <span>{property.rooms} غرف</span>}
          {property.bathrooms != null && <span>{property.bathrooms} حمامات</span>}
          {property.area != null && <span>{property.area} م²</span>}
        </div>

        <div className="mt-auto pt-3 flex items-center justify-between border-t border-slate-100">
          <span className="text-lg font-black text-navy">
            {property.price_display}
            <span className="text-xs font-bold text-slate-400"> ريال</span>
          </span>
          <span className="text-xs font-bold text-gold">
            {property.is_agency_property ? "عقار الوكالة" : "عقار عميل"}
          </span>
        </div>
      </div>
    </Link>
  );
}
