import Link from "next/link";
import Image from "next/image";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { RequestMatchesResponse } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function RequestMatchesPage({
  params,
}: {
  params: Promise<{ requestId: string }>;
}) {
  const { requestId } = await params;
  let data: RequestMatchesResponse;
  try {
    data = await employeeFetch<RequestMatchesResponse>(
      `/employee/requests/${requestId}/matches/`
    );
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }

  const req = data.property_request;

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6 bg-white rounded-2xl shadow-md border border-slate-100 p-6">
        <h1 className="text-2xl font-black text-navy mb-1">
          طلب: {req.customer?.name}
        </h1>
        <p className="text-slate-500 font-medium">{req.customer?.phone}</p>
        <div className="flex flex-wrap gap-3 mt-4 text-sm font-bold">
          <span className="bg-slate-100 rounded-full px-3 py-1">
            {req.request_type}
          </span>
          <span className="bg-slate-100 rounded-full px-3 py-1">
            {req.property_category || req.property_type}
          </span>
          <span className="bg-slate-100 rounded-full px-3 py-1">
            {[req.district, req.city].filter(Boolean).join(" - ")}
          </span>
          <span className="bg-slate-100 rounded-full px-3 py-1">
            {req.price_display}
          </span>
        </div>
      </div>

      <h2 className="text-xl font-black text-navy mb-4">
        العقارات المتوافقة ({data.matches.length})
      </h2>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {data.matches.map((match) => (
          <div
            key={match.id}
            className="bg-white rounded-2xl shadow-md border border-slate-100 overflow-hidden flex flex-col"
          >
            <div className="relative w-full aspect-[4/3] bg-slate-200">
              {match.property.main_image ? (
                <Image
                  src={match.property.main_image}
                  alt={match.property.title}
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  className="object-cover"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-slate-400 font-bold">
                  لا توجد صورة
                </div>
              )}
              <span className="absolute top-3 right-3 bg-navy text-gold text-xs font-black px-3 py-1 rounded-full">
                توافق {Math.round(match.match_score)}%
              </span>
            </div>
            <div className="p-4 flex flex-col gap-2 flex-1">
              <h3 className="font-black text-slate-900 line-clamp-1">
                {match.property.title}
              </h3>
              <p className="text-sm text-slate-500 font-medium">
                {[match.property.district, match.property.city]
                  .filter(Boolean)
                  .join(" - ")}
              </p>
              <p className="text-navy font-black">
                {match.property.price_display} ريال
              </p>

              <div className="flex items-center gap-2 mt-1 text-xs font-bold">
                {match.is_sent_to_customer && (
                  <span className="bg-blue-50 text-blue-600 rounded-full px-2 py-1">
                    تم الإرسال للعميل
                  </span>
                )}
                {match.is_handled && (
                  <span className="bg-emerald-50 text-emerald-600 rounded-full px-2 py-1">
                    تمت المعالجة
                  </span>
                )}
              </div>

              <div className="mt-auto pt-3 flex flex-col gap-2">
                <Link
                  href={`/employee/properties/${match.property.id}`}
                  className="text-center border border-slate-200 rounded-xl py-2 font-bold text-navy hover:bg-slate-50 transition"
                >
                  عرض العقار
                </Link>
                <a
                  href={match.whatsapp_link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-center bg-green-600 text-white rounded-xl py-2 font-black hover:bg-green-700 transition"
                >
                  إرسال عبر واتساب
                </a>
              </div>
            </div>
          </div>
        ))}
        {data.matches.length === 0 && (
          <div className="col-span-full text-center text-slate-400 font-bold py-16">
            لا توجد عقارات متوافقة مع هذا الطلب حالياً
          </div>
        )}
      </div>
    </div>
  );
}
