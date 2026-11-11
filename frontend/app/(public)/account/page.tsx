import Link from "next/link";
import Pagination from "@/components/Pagination";
import PropertyCard from "@/components/PropertyCard";
import { accountListFetch } from "@/lib/api-server";
import type { Paginated, PropertyListItem } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function FavoritesPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const data = await accountListFetch<Paginated<PropertyListItem>>(
    `/me/favorites/?page=${page}`,
    page,
    "/account",
    sp
  );

  if (data.results.length === 0) {
    return (
      <div className="text-center py-16">
        <p className="text-slate-400 font-medium mb-4">لم تحفظ أي عقار بعد</p>
        <Link href="/" className="inline-block px-6 py-2.5 rounded-lg font-bold bg-navy text-white">
          تصفح العقارات
        </Link>
      </div>
    );
  }

  return (
    <>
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
        searchParams={{}}
      />
    </>
  );
}
