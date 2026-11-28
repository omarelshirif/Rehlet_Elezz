import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import Pagination from "@/components/Pagination";
import PropertyCard from "@/components/PropertyCard";
import { accountFetch, accountListFetch, ApiServerError, getFavoriteIds } from "@/lib/api-server";
import type { MyRequest, Paginated, PropertyFilterChoices, PropertyListItem } from "@/lib/types";
import PropertyFilters from "@/components/PropertyFilters";
import { pickPropertyFilters } from "@/lib/property-filters";

export const metadata: Metadata = { title: "العقارات المناسبة لطلبي" };
export const dynamic = "force-dynamic";

export default async function MyRequestMatchesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  // Anything but a number is not a request, and must not reach the API as part of its address.
  if (!/^\d+$/.test(id)) notFound();
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const filters = pickPropertyFilters(sp);
  const filtered = Object.keys(filters).length > 0;

  let request: MyRequest;
  try {
    request = await accountFetch<MyRequest>(`/me/requests/${id}/`);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }

  const [data, favoriteIds] = await Promise.all([
    accountListFetch<Paginated<PropertyListItem> & { filter_options?: PropertyFilterChoices }>(
      `/me/requests/${id}/matches/?${new URLSearchParams({ ...filters, page: String(page) }).toString()}`,
      page,
      `/account/requests/${id}`,
      filters
    ),
    getFavoriteIds(),
  ]);

  return (
    <>
      <Link href="/account/requests" className="text-sm font-medium text-slate-500 hover:text-navy">
        → طلباتي
      </Link>
      <h2 className="text-xl font-bold text-navy mt-3 mb-1">
        عقارات مناسبة لطلبك: {request.request_type} - {request.property_type}
      </h2>
      <p className="text-sm text-slate-500 font-normal mb-6">
        {[request.district, request.city].filter(Boolean).join(" - ")}
      </p>

      {data.filter_options && (data.results.length > 0 || filtered) && (
        <PropertyFilters options={data.filter_options} values={filters} keep={{}} />
      )}
      {data.results.length === 0 ? (
        <p className="text-center text-slate-500 font-medium py-16">
          {filtered ? "لا توجد نتائج بهذه التصنيفات" : "لا توجد عقارات مناسبة حتى الآن"}
        </p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
          {data.results.map((property) => (
            <PropertyCard
              key={property.id}
              property={property}
              favorite={{ loggedIn: true, saved: favoriteIds?.includes(property.id) ?? false }}
            />
          ))}
        </div>
      )}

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
