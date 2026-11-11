import Link from "next/link";
import CancelRequestButton from "@/components/CancelRequestButton";
import Pagination from "@/components/Pagination";
import { accountListFetch } from "@/lib/api-server";
import type { MyRequest, Paginated } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function MyRequestsPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const data = await accountListFetch<Paginated<MyRequest>>(
    `/me/requests/?page=${page}`,
    page,
    "/account/requests",
    sp
  );

  if (data.results.length === 0) {
    return (
      <div className="text-center py-16">
        <p className="text-slate-400 font-medium mb-4">لا توجد طلبات مرسلة من حسابك</p>
        <Link href="/request" className="inline-block px-6 py-2.5 rounded-lg font-bold bg-navy text-white">
          قدم طلبًا عقاريًا
        </Link>
      </div>
    );
  }

  return (
    <>
      <div className="flex flex-col gap-4">
        {data.results.map((request) => (
          <div key={request.id} className="bg-white rounded-xl shadow-sm border border-line p-5">
            <div className="flex items-start justify-between flex-wrap gap-2 mb-2">
              <h2 className="font-bold text-lg text-navy">
                {request.request_type} - {request.property_type}
              </h2>
              <span className="text-sm text-slate-400 font-normal">
                {new Date(request.created_at).toLocaleDateString("ar-EG")}
              </span>
            </div>
            <p className="text-sm text-slate-500 font-normal">
              {[request.district, request.city].filter(Boolean).join(" - ")}
            </p>
            {request.price_display && (
              <p className="text-sm text-slate-700 font-medium mt-1">{request.price_display}</p>
            )}
            <div className="flex items-center gap-3 flex-wrap mt-4">
              {request.match_count > 0 ? (
                <Link
                  href={`/account/requests/${request.id}`}
                  className="px-4 py-2 rounded-lg font-bold text-sm bg-gold text-navy"
                >
                  العقارات المناسبة ({request.match_count})
                </Link>
              ) : (
                <span className="text-sm font-medium text-slate-400">لا توجد عقارات مناسبة حتى الآن</span>
              )}
              <CancelRequestButton requestId={request.id} />
            </div>
          </div>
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
