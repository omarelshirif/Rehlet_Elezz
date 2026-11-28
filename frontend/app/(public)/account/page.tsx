import type { Metadata } from "next";
import Link from "next/link";
import Pagination from "@/components/Pagination";
import PropertyCard from "@/components/PropertyCard";
import { accountListFetch } from "@/lib/api-server";
import type { Paginated, PropertyFilterChoices, PropertyListItem } from "@/lib/types";
import PropertyFilters from "@/components/PropertyFilters";
import { pickPropertyFilters } from "@/lib/property-filters";

export const metadata: Metadata = { title: "المفضلة" };
export const dynamic = "force-dynamic";

export default async function FavoritesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const filters = pickPropertyFilters(sp);
  const data = await accountListFetch<Paginated<PropertyListItem> & { filter_options?: PropertyFilterChoices }>(
    `/me/favorites/?${new URLSearchParams({ ...filters, page: String(page) }).toString()}`,
    page,
    "/account",
    filters
  );
  const filtered = Object.keys(filters).length > 0;

  if (data.results.length === 0 && !filtered) {
    return (
      <div className="text-center py-16">
        <p className="text-slate-500 font-medium mb-4">لم تحفظ أي عقار بعد</p>
        <Link href="/" className="btn btn-primary">
          تصفح العقارات
        </Link>
      </div>
    );
  }

  return (
    <>
      {data.filter_options && <PropertyFilters options={data.filter_options} values={filters} keep={{}} />}
      {data.results.length === 0 && <p className="text-center text-slate-500 font-medium py-16">لا توجد نتائج بهذه التصنيفات</p>}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {data.results.map((property) => (
          <PropertyCard
            key={property.id}
            property={property}
            favorite={{ loggedIn: true, saved: true }}
          />
        ))}
      </div>
      <Pagination
        page={page}
        hasNext={Boolean(data.next)}
        hasPrevious={Boolean(data.previous)}
        count={data.count}
        totalPages={data.total_pages}
        pageSize={data.page_size}
        searchParams={filters}
      />
    </>
  );
}
