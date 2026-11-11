import Link from "next/link";
import Pagination from "@/components/Pagination";
import { accountListFetch } from "@/lib/api-server";
import type { MyInquiry, Paginated } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function MyInquiriesPage({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  const sp = await searchParams;
  const page = Number(sp.page) > 0 ? Number(sp.page) : 1;
  const data = await accountListFetch<Paginated<MyInquiry>>(
    `/me/inquiries/?page=${page}`,
    page,
    "/account/inquiries",
    sp
  );

  if (data.results.length === 0) {
    return (
      <p className="text-center text-slate-400 font-medium py-16">
        لا توجد استفسارات مرسلة من حسابك. يمكنك إرسال استفسار من صفحة أي عقار.
      </p>
    );
  }

  return (
    <>
      <div className="flex flex-col gap-4">
        {data.results.map((inquiry) => (
          <div key={inquiry.id} className="bg-white rounded-xl shadow-sm border border-line p-5">
            <div className="flex items-start justify-between flex-wrap gap-2 mb-2">
              {inquiry.property_active ? (
                <Link
                  href={`/properties/${inquiry.property}`}
                  className="font-bold text-lg text-navy hover:text-gold-deep transition"
                >
                  {inquiry.property_title}
                </Link>
              ) : (
                <span className="font-bold text-lg text-slate-400">
                  {inquiry.property_title} (انتهى الإعلان)
                </span>
              )}
              <span className="bg-slate-100 text-slate-700 text-sm font-medium rounded-full px-3 py-1">
                {inquiry.status_label}
              </span>
            </div>
            <p className="text-sm text-slate-600 font-normal whitespace-pre-line">{inquiry.message}</p>
            <p className="text-xs text-slate-400 font-normal mt-2">
              {new Date(inquiry.created_at).toLocaleDateString("ar-EG")}
            </p>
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
