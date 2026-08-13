import { apiGet } from "@/lib/api";
import type { Paginated, PropertyListItem } from "@/lib/types";
import PropertyCard from "@/components/PropertyCard";
import Pagination from "@/components/Pagination";
import FilterBar from "@/components/FilterBar";

export const dynamic = "force-dynamic";

interface HomeSearchParams {
  source?: string;
  q?: string;
  purpose?: string;
  min_price?: string;
  max_price?: string;
  page?: string;
}

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<HomeSearchParams>;
}) {
  const sp = await searchParams;
  const source = sp.source === "customers" ? "customers" : "agency";
  const q = sp.q || "";
  const purpose = sp.purpose || "";
  const minPrice = sp.min_price || "";
  const maxPrice = sp.max_price || "";
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const params = new URLSearchParams();
  params.set("source", source);
  if (q) params.set("q", q);
  if (purpose) params.set("purpose", purpose);
  if (minPrice) params.set("min_price", minPrice);
  if (maxPrice) params.set("max_price", maxPrice);
  params.set("page", String(page));

  let data: Paginated<PropertyListItem> | null = null;
  let error: string | null = null;
  try {
    data = await apiGet<Paginated<PropertyListItem>>(
      `/properties/?${params.toString()}`
    );
  } catch {
    error = "تعذر تحميل العقارات حالياً، حاول مرة أخرى لاحقاً.";
  }

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-8 text-center">
        <h1 className="text-3xl md:text-4xl font-black text-navy mb-2">
          ابحث عن عقارك المثالي
        </h1>
        <p className="text-slate-500 font-medium">
          تصفح أحدث العقارات المتاحة للبيع والإيجار
        </p>
      </div>

      <div className="mb-8">
        <FilterBar
          source={source}
          q={q}
          purpose={purpose}
          minPrice={minPrice}
          maxPrice={maxPrice}
        />
      </div>

      {error && (
        <div className="text-center text-red-600 font-bold py-10">{error}</div>
      )}

      {data && (
        <>
          <p className="text-slate-500 font-bold mb-4">
            {data.count} عقار متاح
          </p>

          {data.results.length === 0 ? (
            <div className="text-center text-slate-400 font-bold py-20">
              لا توجد نتائج مطابقة لبحثك
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
              {data.results.map((property) => (
                <PropertyCard key={property.id} property={property} />
              ))}
            </div>
          )}

          <Pagination
            page={page}
            hasNext={Boolean(data.next)}
            hasPrevious={Boolean(data.previous)}
            searchParams={{
              source,
              q,
              purpose,
              min_price: minPrice,
              max_price: maxPrice,
            }}
          />
        </>
      )}
    </div>
  );
}
