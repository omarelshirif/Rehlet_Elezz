import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";
import NajdiBand from "@/components/NajdiBand";
import PropertyPrice from "@/components/PropertyPrice";
import { apiGet, ApiError } from "@/lib/api";
import { getFavoriteIds } from "@/lib/api-server";
import type { Paginated, PropertyFilterChoices, PropertyListItem, PropertyFilterOptions } from "@/lib/types";
import { pickSort, queryOf } from "@/lib/list-params";
import { pickPropertyFilters, type PropertyFilterValues } from "@/lib/property-filters";
import PropertyCard from "@/components/PropertyCard";
import Pagination from "@/components/Pagination";
import FilterBar from "@/components/FilterBar";
import SortSelect from "@/components/SortSelect";
import { AVAILABLE_LISTINGS, counted } from "./_lib/format";

export const dynamic = "force-dynamic";

type HomeSearchParams = Record<string, string | string[] | undefined>;

interface ListState {
  source: "all" | "agency" | "customers";
  q: string;
  filters: PropertyFilterValues;
  sort: string;
  page: number;
}

// The site's own order (most photos, then newest) is what the list has when nothing is asked,
// so it comes first and stays out of the address. Visitors are not offered an order by price:
// the owner took it out, as the sources' own prices put placeholders ("1 ريال") and slips
// first whichever way it runs. The price filter narrows by price instead.
const SITE_ORDER = "photos";
const SORT_OPTIONS = [
  { value: SITE_ORDER, label: "الأكثر صورًا" },
  { value: "-date", label: "الأحدث" },
  { value: "-area", label: "المساحة: الأكبر أولًا" },
  { value: "area", label: "المساحة: الأصغر أولًا" },
] as const;

const NO_FILTER_OPTIONS: PropertyFilterChoices = { purposes: [], types: [], cities: [], districts: [] };

function readState(sp: HomeSearchParams): ListState {
  return {
    source: sp.source === "customers" || sp.source === "agency" ? sp.source : "all",
    q: typeof sp.q === "string" ? sp.q.trim() : "",
    filters: pickPropertyFilters(sp),
    sort: pickSort(typeof sp.sort === "string" ? sp.sort : undefined, ["date", "area"], SITE_ORDER),
    page: Number(sp.page) > 0 ? Number(sp.page) : 1,
  };
}

/** What the list is showing, for its heading and the tab's title. Nothing on arrival, where the
 * welcome takes the heading's place. */
function listHeading({ source, q, filters, page }: ListState): string | null {
  const within = source === "agency" ? "عقاراتنا" : source === "customers" ? "عقارات العملاء" : null;
  if (q || Object.keys(filters).length > 0) {
    const found = q ? `نتائج البحث عن «${q}»` : "نتائج البحث";
    return within ? `${found} في ${within}` : found;
  }
  if (within) return within;
  return page > 1 ? "كل العقارات" : null;
}

export async function generateMetadata({
  searchParams,
}: {
  searchParams: Promise<HomeSearchParams>;
}): Promise<Metadata> {
  const state = readState(await searchParams);
  const heading = listHeading(state);
  // On arrival the site's own name is the title.
  if (!heading) return {};
  return { title: state.page > 1 ? `${heading} - صفحة ${state.page}` : heading };
}

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<HomeSearchParams>;
}) {
  const state = readState(await searchParams);
  const { source, q, filters, sort, page } = state;
  const chosenSort = sort === SITE_ORDER ? undefined : sort;
  // What every link on the page carries on; what is at its default stays out of the address.
  const kept = { ...filters, source: source === "all" ? undefined : source, q };

  // What narrows the list. The filter menus are asked with the same, so each choice's count is
  // of the listings the other filters leave and not of the whole site.
  const narrowing = new URLSearchParams(filters);
  narrowing.set("source", source);
  if (q) narrowing.set("q", q);
  const params = new URLSearchParams(narrowing);
  if (chosenSort) params.set("sort", chosenSort);
  params.set("page", String(page));

  // The three don't depend on each other, so the page waits for the slowest, not their sum.
  const [filterOptions, favoriteIds, list] = await Promise.all([
    // The filters are a convenience: the listings should still show without them.
    apiGet<PropertyFilterOptions>(`/properties/filters/?${narrowing.toString()}`).catch(
      (): PropertyFilterOptions => ({ districts: [], property_types: [] })
    ),
    getFavoriteIds(),
    apiGet<Paginated<PropertyListItem>>(`/properties/?${params.toString()}`).then(
      (data) => ({ data, pageIsGone: false }),
      (err: unknown) => ({ data: null, pageIsGone: err instanceof ApiError && err.status === 404 && page > 1 })
    ),
  ]);
  const { data } = list;

  // The list shrinks as listings end, so a saved page number can stop existing.
  if (list.pageIsGone) redirect(`/${queryOf({ ...kept, sort: chosenSort })}`);

  // The welcome only makes sense on arrival, not while someone is working through results.
  const heading = listHeading(state);
  const isFiltered = Boolean(q) || Object.keys(filters).length > 0 || source !== "all";
  // The first listings that have a photo: the welcome shows real homes, not stock pictures.
  const showcase = (data?.results ?? [])
    .filter((item): item is PropertyListItem & { main_image: string } => Boolean(item.main_image))
    .slice(0, 3);

  return (
    <>
      {heading === null ? (
        <section className="bg-navy text-white">
          <div className="container mx-auto px-4 pt-12 pb-20 md:pt-16 md:pb-24 grid md:grid-cols-2 gap-10 items-center">
            <div>
              <h1 className="text-4xl md:text-5xl xl:text-6xl font-bold">عقارك في الرياض يبدأ من هنا</h1>
              <p className="text-slate-300 mt-5 max-w-md text-lg leading-relaxed">
                تصفّح عقارات البيع والإيجار، أو أخبرنا بما تبحث عنه ونرشّح لك الأنسب.
              </p>
              <div className="flex flex-wrap items-center gap-5 mt-8">
                <Link
                  href="/request"
                  className="btn btn-accent btn-lg"
                >
                  قدّم طلبك العقاري
                </Link>
                <a href="#listings" className="font-medium text-slate-200 underline underline-offset-8 hover:text-white">
                  تصفّح العقارات
                </a>
              </div>
            </div>

            {showcase.length === 3 && (
              // Not preloaded: on a phone these three are hidden, and a preload would fetch them anyway.
              <div className="hidden md:grid grid-cols-2 grid-rows-2 gap-3 h-[22rem]">
                {showcase.map((item, index) => (
                  <Link
                    key={item.id}
                    href={`/properties/${item.id}`}
                    className={`group relative overflow-hidden rounded-lg bg-white/5 ${index === 0 ? "row-span-2" : ""}`}
                  >
                    <Image
                      src={item.main_image}
                      alt={item.title}
                      fill
                      sizes="(max-width: 1280px) 25vw, 320px"
                      className="object-cover group-hover:scale-[1.03] transition-transform duration-500"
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
          <h1 className="page-title">{heading}</h1>
        </section>
      )}

      <div id="listings" className={`container mx-auto px-4 pb-10 scroll-mt-20 ${heading === null ? "-mt-16 relative" : "pt-5"}`}>
        <div className="mb-8">
          <FilterBar
            source={source}
            q={q}
            filters={filters}
            options={filterOptions.filter_options ?? NO_FILTER_OPTIONS}
            sort={chosenSort}
          />
        </div>

        {!data && (
          <div role="alert" className="text-center text-danger font-medium py-10">
            تعذر تحميل العقارات حالياً، حاول مرة أخرى لاحقاً.
          </div>
        )}

        {data && data.results.length === 0 && (
          // The best moment to offer the request form: someone looked for a home and found none.
          <div className="card px-6 py-14 text-center">
            <h2 className="text-lg font-bold text-navy mb-2">
              {isFiltered ? "لا توجد عقارات مطابقة لبحثك الآن" : "لا توجد عقارات معروضة الآن"}
            </h2>
            <p className="text-slate-500 mb-6 max-w-md mx-auto">
              أخبرنا بما تبحث عنه، وسيتواصل معك فريقنا عند توفّر عقار يناسبك.
            </p>
            <div className="flex flex-wrap justify-center gap-3">
              <Link href="/request" className="btn btn-accent">
                قدّم طلبك العقاري
              </Link>
              {isFiltered && (
                <Link href="/" className="btn btn-outline">
                  مسح البحث والتصنيفات
                </Link>
              )}
            </div>
          </div>
        )}

        {data && data.results.length > 0 && (
          <>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <h2 className="text-lg font-bold text-navy">{counted(data.count, AVAILABLE_LISTINGS)}</h2>
              <SortSelect
                options={SORT_OPTIONS}
                sort={sort}
                keep={kept}
              />
            </div>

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

            <Pagination
              page={page}
              hasNext={Boolean(data.next)}
              hasPrevious={Boolean(data.previous)}
              count={data.count}
              totalPages={data.total_pages}
              pageSize={data.page_size}
              searchParams={{ ...kept, sort: chosenSort }}
            />
          </>
        )}
      </div>
    </>
  );
}
