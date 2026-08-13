import Link from "next/link";
import Image from "next/image";
import { employeeFetch } from "@/lib/api-server";
import type { Paginated, PropertyListItem } from "@/lib/types";
import Pagination from "@/components/Pagination";

export const dynamic = "force-dynamic";

export default async function EmployeePropertiesPage({
  searchParams,
}: {
  searchParams: Promise<{ type?: string; page?: string }>;
}) {
  const sp = await searchParams;
  const type = sp.type === "customer" ? "customer" : "agency";
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const data = await employeeFetch<Paginated<PropertyListItem>>(
    `/employee/properties/?type=${type}&page=${page}`
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="text-3xl font-black text-navy">العقارات</h1>
          <p className="text-slate-500 font-medium">{data.count} عقار</p>
        </div>
        <Link
          href="/employee/properties/new"
          className="bg-[#eab308] text-[#0f172a] px-6 py-2.5 rounded-xl font-black hover:bg-[#d9a706] transition"
        >
          + إضافة عقار جديد
        </Link>
      </div>

      <div className="flex gap-3 mb-6">
        <Link
          href="/employee/properties?type=agency"
          className={`px-5 py-2 rounded-xl font-bold transition ${
            type === "agency" ? "bg-navy text-white" : "bg-white text-slate-600 border border-slate-200"
          }`}
        >
          عقارات الوكالة
        </Link>
        <Link
          href="/employee/properties?type=customer"
          className={`px-5 py-2 rounded-xl font-bold transition ${
            type === "customer" ? "bg-navy text-white" : "bg-white text-slate-600 border border-slate-200"
          }`}
        >
          عقارات العملاء
        </Link>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {data.results.map((property) => (
          <Link
            key={property.id}
            href={`/employee/properties/${property.id}`}
            className="bg-white rounded-2xl shadow-md border border-slate-100 overflow-hidden hover:shadow-xl transition"
          >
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
                <div className="w-full h-full flex items-center justify-center text-slate-400 font-bold">
                  لا توجد صورة
                </div>
              )}
            </div>
            <div className="p-4">
              <h3 className="font-black text-slate-900 line-clamp-1">
                {property.title}
              </h3>
              <p className="text-sm text-slate-500 font-medium">
                {[property.district, property.city].filter(Boolean).join(" - ")}
              </p>
              <p className="text-navy font-black mt-2">{property.price_display} ريال</p>
            </div>
          </Link>
        ))}
        {data.results.length === 0 && (
          <div className="col-span-full text-center text-slate-400 font-bold py-16">
            لا توجد عقارات
          </div>
        )}
      </div>

      <Pagination
        page={page}
        hasNext={Boolean(data.next)}
        hasPrevious={Boolean(data.previous)}
        searchParams={{ type }}
      />
    </div>
  );
}
