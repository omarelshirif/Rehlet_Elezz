import Link from "next/link";
import Image from "next/image";
import { employeeListFetch } from "@/lib/api-server";
import type { Paginated, PropertyListItem } from "@/lib/types";
import ListSearch from "@/components/ListSearch";
import Pagination from "@/components/Pagination";
import PropertyPrice from "@/components/PropertyPrice";
import RestoreButton from "@/components/RestoreButton";

export const dynamic = "force-dynamic";

export default async function EmployeePropertiesPage({
  searchParams,
}: {
  searchParams: Promise<{ type?: string; page?: string; q?: string; assigned?: string; hidden?: string }>;
}) {
  const sp = await searchParams;
  const type = sp.type === "agency" ? "agency" : "customer";
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const q = sp.q || "";
  const assigned = sp.assigned === "me" || sp.assigned === "none" ? sp.assigned : "";

  const hidden = sp.hidden === "1";

  const query = new URLSearchParams({ type, page: String(page) });
  if (hidden) query.set("hidden", "1");
  if (q) query.set("q", q);
  if (assigned) query.set("assigned", assigned);
  const data = await employeeListFetch<Paginated<PropertyListItem>>(
    `/employee/properties/?${query.toString()}`,
    page,
    "/employee/properties",
    sp
  );

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-navy">العقارات</h1>
          <p className="text-slate-500 font-normal">{data.count} عقار</p>
        </div>
        <Link
          href="/employee/properties/new"
          className="bg-gold text-navy px-6 py-2.5 rounded-lg font-bold hover:brightness-95 transition"
        >
          + إضافة عقار جديد
        </Link>
      </div>

      <div className="flex gap-3 mb-6">
        <Link
          href="/employee/properties?type=agency"
          className={`px-5 py-2 rounded-lg font-medium transition ${
            type === "agency" ? "bg-navy text-white" : "bg-white text-slate-600 border border-line"
          }`}
        >
          عقاراتنا
        </Link>
        <Link
          href="/employee/properties?type=customer"
          className={`px-5 py-2 rounded-lg font-medium transition ${
            type === "customer" ? "bg-navy text-white" : "bg-white text-slate-600 border border-line"
          }`}
        >
          عقارات العملاء
        </Link>
        <Link
          href={`/employee/properties?type=${type}&hidden=1`}
          className={`px-5 py-2 rounded-lg font-medium transition ${
            hidden ? "bg-navy text-white" : "bg-white text-slate-600 border border-line"
          }`}
        >
          المحذوفة
        </Link>
      </div>

      <ListSearch
        placeholder="ابحث بالعنوان أو الحي أو رقم الإعلان أو المعلن..."
        q={q}
        keep={{ type, hidden: hidden ? "1" : undefined }}
        assigned={assigned}
      />

      {hidden && data.results.length > 0 && (
        <div className="bg-white rounded-xl shadow-sm border border-line divide-y divide-slate-100 mb-6">
          {data.results.map((property) => (
            <div key={property.id} className="flex items-center justify-between gap-3 p-4">
              <span className="font-medium text-slate-800">
                {property.title}
                <span className="block text-xs text-slate-400 font-normal">
                  {[property.district, property.city].filter(Boolean).join(" - ")}
                </span>
              </span>
              <RestoreButton endpoint={`/api/employee/properties/${property.id}/restore`} />
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {!hidden && data.results.map((property) => (
          <Link
            key={property.id}
            href={`/employee/properties/${property.id}`}
            className="bg-white rounded-xl shadow-sm border border-line overflow-hidden hover:shadow-md transition"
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
                <div className="w-full h-full flex items-center justify-center text-slate-400 font-medium">
                  لا توجد صورة
                </div>
              )}
            </div>
            <div className="p-4">
              <h3 className="font-bold text-slate-900 line-clamp-1">
                {property.title}
                {property.is_active === false && (
                  <span className="bg-red-50 text-red-600 text-xs font-medium rounded-full px-2 py-1 ms-2">
                    انتهى
                  </span>
                )}
              </h3>
              <p className="text-sm text-slate-500 font-normal">
                {[property.district, property.city].filter(Boolean).join(" - ")}
              </p>
              <p className="text-navy font-bold mt-2"><PropertyPrice price={property.price_display} period={property.price_period} /></p>
            </div>
          </Link>
        ))}
        {data.results.length === 0 && (
          <div className="col-span-full text-center text-slate-400 font-medium py-16">
            لا توجد عقارات
          </div>
        )}
      </div>

      <Pagination
        page={page}
        hasNext={Boolean(data.next)}
        hasPrevious={Boolean(data.previous)}
        searchParams={{ type, q, assigned, hidden: hidden ? "1" : undefined }}
      />
    </div>
  );
}
