import DeleteRequestButton from "@/components/DeleteRequestButton";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ApiServerError, employeeFetch } from "@/lib/api-server";
import type { EmployeeMatchesResponse } from "@/lib/types";
import Pagination from "@/components/Pagination";
import SortHeader from "@/components/SortHeader";
import CustomerIdentityBadge from "@/components/CustomerIdentity";
import SourceDate, { SeriousBadge } from "@/components/SourceDate";
import MatchFilters from "@/components/MatchFilters";
import { hrefWith, pickPageSize, pickSort } from "@/lib/list-params";
import { pickMatchFilters } from "@/lib/match-filters";
import CustomerLink from "@/components/CustomerLink";

const NUMBER = new Intl.NumberFormat("en-US");

const SORTS = ["score", "count", "date", "customer", "type", "category", "district"] as const;
const DEFAULT_SORT = "-score";
const PAGE_SIZES = [25, 50, 100] as const;

async function getMatches(query: URLSearchParams): Promise<EmployeeMatchesResponse | null> {
  try {
    return await employeeFetch<EmployeeMatchesResponse>(`/employee/matches/?${query.toString()}`);
  } catch (err) {
    // The list shrinks as matches get hidden, so a saved page number can stop existing.
    if (err instanceof ApiServerError && err.status === 404) return null;
    throw err;
  }
}

interface Props {
  /** Which listings the matches are with: public ads, owners' listings or brokers' listings. */
  kind: "ad" | "owner" | "broker";
  title: string;
  /** The page's own address, for links that keep the filters. */
  basePath: string;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

/** One smart match list. Matches with each kind of listing have their own page and numbers. */
export default async function SmartMatchesList({ kind, title, basePath, searchParams }: Props) {
  const sp = await searchParams;
  const text = (name: string) => (typeof sp[name] === "string" ? sp[name] : undefined);
  const page = Number(text("page")) > 0 ? Number(text("page")) : 1;
  const sort = pickSort(text("sort"), SORTS, DEFAULT_SORT);
  const pageSize = pickPageSize(text("page_size"), PAGE_SIZES);
  const filters = pickMatchFilters(sp);
  const filtered = Object.keys(filters).length > 0;
  const kindQuery: Record<string, string> = kind === "ad" ? {} : { kind };
  const listOptions = {
    sort: sort === DEFAULT_SORT ? undefined : sort,
    page_size: pageSize === PAGE_SIZES[0] ? undefined : String(pageSize),
  };
  const keep = { ...filters, ...listOptions };

  const data = await getMatches(
    new URLSearchParams({ ...filters, ...kindQuery, page: String(page), sort, page_size: String(pageSize) })
  );
  if (!data) redirect(`${basePath}${hrefWith(keep).replace(/^\?$/, "")}`);
  const sortProps = { sort, defaultSort: DEFAULT_SORT, keep };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-navy">{title}</h1>
        <p className="text-slate-500 font-normal">
          {NUMBER.format(data.total_matches_found)} توافق مكتشف عبر {NUMBER.format(data.count)} طلب
          {filtered && " مطابق للبحث"}
        </p>
      </div>


      <MatchFilters options={data.filter_options} values={filters} keep={listOptions} oursCount={data.our_requests} />

      <div className="bg-white rounded-xl shadow-sm border border-line overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="table-head">
              <SortHeader label="العميل" name="customer" {...sortProps} />
              <SortHeader label="نوع الطلب" name="type" {...sortProps} />
              <SortHeader label="تاريخ الطلب" name="date" firstDescending {...sortProps} />
              <SortHeader label="التصنيف" name="category" {...sortProps} />
              <SortHeader label="المدينة / الحي" name="district" {...sortProps} />
              <SortHeader label="أعلى تطابق" name="score" firstDescending {...sortProps} />
              <SortHeader label="عدد التوافقات" name="count" firstDescending {...sortProps} />
              <th className="p-4">بانتظار التواصل</th>
              <th className="p-4">الإرسال للعميل</th>
              <th className="p-4"></th>
            </tr>
          </thead>
          <tbody>
            {data.matches.map((req) => (
              <tr key={req.id} className="border-t border-line">
                <td className="p-4 font-medium text-slate-800 min-w-32">
                  <CustomerLink customer={req.customer} />
                  {(req.customer_requests ?? 0) > 0 && (
                    <span className="ms-2 inline-block rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600 whitespace-nowrap">
                      طلباته: {req.customer_requests}
                    </span>
                  )}
                  <div className="text-xs text-slate-500 font-normal">
                    <span dir="ltr">{req.customer?.phone || "الرقم غير متاح"}</span>
                  </div>
                  {req.customer?.identity && (
                    <div className="mt-1">
                      <CustomerIdentityBadge identity={req.customer.identity} />
                    </div>
                  )}
                </td>
                <td className="p-4">
                  {req.request_type}
                  {req.is_serious && (
                    <div className="mt-1">
                      <SeriousBadge />
                    </div>
                  )}
                </td>
                <td className="p-4 whitespace-nowrap text-slate-600">
                  <SourceDate date={req.requested_at} addedAt={req.created_at} />
                </td>
                <td className="p-4">{req.property_category || req.property_type}</td>
                <td className="p-4">
                  {[req.district, req.city].filter(Boolean).join(" - ")}
                </td>
                <td className="p-4 font-bold text-navy">
                  {req.best_match_score > 0 ? <span dir="ltr">{req.best_match_score}%</span> : "—"}
                </td>
                <td className="p-4 font-bold text-navy">
                  {/* Separate boxes: next to each other in one line of text, the browser
                      joins the two numbers, so 9 and "9 جديد" read as "99 جديد". */}
                  <div className="flex items-center gap-2">
                    <span>{req.total_matches}</span>
                    {req.new_matches > 0 && (
                      <span className="bg-gold text-navy text-xs font-bold rounded-full px-2 py-0.5 whitespace-nowrap">
                        {req.new_matches} جديد
                      </span>
                    )}
                  </div>
                  {(req.our_matches ?? 0) > 0 && (
                    <span className="mt-1 inline-block bg-navy text-gold text-xs font-bold rounded-full px-2 py-0.5 whitespace-nowrap">
                      {req.our_matches} من عقاراتنا
                    </span>
                  )}
                </td>
                <td className="p-4 font-medium text-slate-600">{req.pending_matches}</td>
                <td className="p-4">
                  {req.sent_matches > 0 ? (
                    <span className="bg-emerald-50 text-emerald-700 text-xs font-bold rounded-full px-2 py-1 whitespace-nowrap">
                      تم إرسال {req.sent_matches} {req.sent_matches === 1 ? "عقار" : "عقارات"}
                    </span>
                  ) : (
                    <span className="bg-slate-100 text-slate-500 text-xs font-medium rounded-full px-2 py-1 whitespace-nowrap">
                      لم يُرسل بعد
                    </span>
                  )}
                </td>
                <td className="py-4 ps-2 pe-4">
                  <div className="flex flex-col items-start gap-2">
                    <Link
                      href={`/employee/matches/${req.id}${hrefWith(kindQuery).replace(/^\?$/, "")}`}
                      className="rounded-lg border border-navy px-3 py-1.5 text-xs font-semibold text-navy whitespace-nowrap hover:bg-navy hover:text-white transition"
                    >
                      عرض
                    </Link>
                    <DeleteRequestButton requestId={req.id} permanent={!req.external_id} label="حذف" />
                  </div>
                </td>
              </tr>
            ))}
            {data.matches.length === 0 && (
              <tr>
                <td colSpan={10}className="p-8 text-center text-slate-500 font-medium">
                  {filtered ? "لا توجد طلبات تطابق الفلاتر المختارة" : "لا توجد توافقات حالياً"}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <Pagination
        page={page}
        hasNext={Boolean(data.next)}
        hasPrevious={Boolean(data.previous)}
        searchParams={keep}
        count={data.count}
        totalPages={data.total_pages}
        pageSize={data.page_size}
        pageSizes={PAGE_SIZES}
      />
    </div>
  );
}
