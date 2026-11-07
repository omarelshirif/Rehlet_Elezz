import Link from "next/link";

export default function Pagination({
  page,
  hasNext,
  hasPrevious,
  searchParams,
}: {
  page: number;
  hasNext: boolean;
  hasPrevious: boolean;
  searchParams: Record<string, string | undefined>;
}) {
  if (!hasNext && !hasPrevious && page === 1) return null;

  const buildHref = (targetPage: number) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(searchParams)) {
      if (value) params.set(key, value);
    }
    params.set("page", String(targetPage));
    return `?${params.toString()}`;
  };

  return (
    <div className="flex items-center justify-center gap-4 mt-10">
      {hasPrevious ? (
        <Link
          href={buildHref(page - 1)}
          className="px-5 py-2 rounded-lg font-medium bg-navy text-white hover:bg-slate-800 transition"
        >
          السابق
        </Link>
      ) : (
        <span className="px-5 py-2 rounded-lg font-medium bg-navy text-white opacity-30 cursor-not-allowed">
          السابق
        </span>
      )}
      <span className="font-bold text-slate-700">صفحة {page}</span>
      {hasNext ? (
        <Link
          href={buildHref(page + 1)}
          className="px-5 py-2 rounded-lg font-medium bg-navy text-white hover:bg-slate-800 transition"
        >
          التالي
        </Link>
      ) : (
        <span className="px-5 py-2 rounded-lg font-medium bg-navy text-white opacity-30 cursor-not-allowed">
          التالي
        </span>
      )}
    </div>
  );
}
