import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";
import NajdiBand from "@/components/NajdiBand";
import PropertyPrice from "@/components/PropertyPrice";
import { apiGet, ApiError } from "@/lib/api";
import { getFavoriteIds } from "@/lib/api-server";
import type { Paginated, PropertyListItem, PropertyFilterOptions } from "@/lib/types";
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
  district?: string;
  property_type?: string;
  page?: string;
}

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<HomeSearchParams>;
}) {
  const sp = await searchParams;
  const source = sp.source === "customers" || sp.source === "agency" ? sp.source : "all";
  const q = sp.q || "";
  const purpose = sp.purpose || "";
  const minPrice = sp.min_price || "";
  const maxPrice = sp.max_price || "";
  const district = sp.district || "";
  const propertyType = sp.property_type || "";
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;

  const params = new URLSearchParams();
  params.set("source", source);
  if (q) params.set("q", q);
  if (purpose) params.set("purpose", purpose);
  if (minPrice) params.set("min_price", minPrice);
  if (maxPrice) params.set("max_price", maxPrice);
  if (district) params.set("district", district);
  if (propertyType) params.set("property_type", propertyType);
  params.set("page", String(page));

  // The filters are a convenience: the listings should still show without them.
  const filterOptions = await apiGet<PropertyFilterOptions>(
    `/properties/filters/?source=${source}`
  ).catch(() => ({ districts: [], property_types: [] }));

  const favoriteIds = await getFavoriteIds();

  let data: Paginated<PropertyListItem> | null = null;
  let error: string | null = null;
  let pageIsGone = false;
  try {
    data = await apiGet<Paginated<PropertyListItem>>(
      `/properties/?${params.toString()}`
    );
  } catch (err) {
    pageIsGone = err instanceof ApiError && err.status === 404 && page > 1;
    error = "تعذر تحميل العقارات حالياً، حاول مرة أخرى لاحقاً.";
  }

  // The list shrinks as listings end, so a saved page number can stop existing.
  if (pageIsGone) {
    params.delete("page");
    redirect(`/?${params.toString()}`);
  }

  // The welcome only makes sense on arrival, not while someone is working through results.
  const isLanding = !q && !purpose && !minPrice && !maxPrice && !district && !propertyType && source === "all" && page === 1;
  // The newest listings that have a photo: the welcome shows real homes, not stock pictures.
  const showcase = (data?.results ?? []).filter((item) => item.main_image).slice(0, 3);

  return (
    <>
      {isLanding ? (
        <section className="bg-navy text-white">
          <div className="container mx-auto px-4 pt-12 pb-20 md:pt-16 md:pb-24 grid md:grid-cols-2 gap-10 items-center">
            <div>
              <h1 className="text-4xl md:text-6xl font-bold leading-[1.25] text-balance">عقارك في الرياض يبدأ من هنا</h1>
              <p className="text-slate-300 mt-5 max-w-md text-lg leading-relaxed">
                تصفّح عقارات البيع والإيجار، أو أخبرنا بما تبحث عنه ونرشّح لك الأنسب.
              </p>
              <div className="flex flex-wrap items-center gap-5 mt-8">
                <Link
                  href="/request"
                  className="px-6 py-3 rounded-lg font-bold bg-gold text-navy hover:brightness-95 transition"
                >
                  قدّم طلبك العقاري
                </Link>
                <a href="#listings" className="font-medium text-slate-200 underline underline-offset-8 hover:text-white">
                  تصفّح العقارات
                </a>
              </div>
            </div>

            {showcase.length === 3 && (
              <div className="hidden md:grid grid-cols-2 grid-rows-2 gap-3 h-[22rem]">
                {showcase.map((item, index) => (
                  <Link
                    key={item.id}
                    href={`/properties/${item.id}`}
                    className={`group relative overflow-hidden rounded-lg bg-white/5 ${index === 0 ? "row-span-2" : ""}`}
                  >
                    <Image
                      src={item.main_image as string}
                      alt={item.title}
                      fill
                      sizes="(max-width: 1280px) 25vw, 320px"
                      className="object-cover group-hover:scale-[1.03] transition-transform duration-500"
                      priority={index === 0}
                    />
                    <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-navy/90 to-transparent p-3 pt-10 text-sm">
                      <span className="block font-bold">
                        <PropertyPrice price={item.price_display} period={item.price_period} />
                      </span>
                      <span className="block text-slate-300 text-xs">{item.district || item.city}</span>
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </div>
          <NajdiBand color="#f6f7f9" />
        </section>
      ) : (
        <section className="container mx-auto px-4 pt-8">
          <h1 className="text-2xl font-bold text-navy">نتائج البحث</h1>
        </section>
      )}

      <div id="listings" className={`container mx-auto px-4 pb-10 scroll-mt-20 ${isLanding ? "-mt-16 relative" : "pt-5"}`}>
        <div className="mb-8">
          <FilterBar
            source={source}
            q={q}
            purpose={purpose}
            minPrice={minPrice}
            maxPrice={maxPrice}
            district={district}
            propertyType={propertyType}
            options={filterOptions}
          />
        </div>

      {error && (
        <div className="text-center text-red-600 font-medium py-10">{error}</div>
      )}

      {data && (
        <>
          <h2 className="text-lg font-bold text-navy mb-4">
            {data.count.toLocaleString("en-US")} عقار متاح
          </h2>

          {data.results.length === 0 ? (
            <div className="text-center text-slate-400 font-medium py-20">
              لا توجد نتائج مطابقة لبحثك
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
              {data.results.map((property) => (
                <PropertyCard
                  key={property.id}
                  property={property}
                  favorite={{
                    loggedIn: favoriteIds !== null,
                    saved: favoriteIds?.includes(property.id) ?? false,
                  }}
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
            searchParams={{
              source,
              q,
              purpose,
              min_price: minPrice,
              max_price: maxPrice,
              district,
              property_type: propertyType,
            }}
          />
        </>
      )}
      </div>
    </>
  );
}
