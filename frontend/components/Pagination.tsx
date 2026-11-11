"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, useTransition, type FormEvent, type ReactNode } from "react";
import { hrefWith } from "@/lib/list-params";
import PendingMark, { Spinner } from "@/components/PendingMark";

interface Props {
  page: number;
  hasNext: boolean;
  hasPrevious: boolean;
  /** The page's other filters, kept on every page link. */
  searchParams: Record<string, string | undefined>;
  /** All the rows, and how many pages they take. Without them only "previous / next" is shown. */
  count?: number;
  totalPages?: number;
  pageSize?: number;
  /** Offer a "rows per page" choice; the first size is the default. */
  pageSizes?: readonly number[];
}

const NUMBER = new Intl.NumberFormat("en-US");

/** Page numbers around the current one, with the first and last always shown and gaps between. */
export function pageWindow(page: number, total: number): (number | "gap")[] {
  const wanted = new Set([1, total, page - 1, page, page + 1]);
  // Near either end, show a few more so the row keeps the same length.
  if (page <= 4) [2, 3, 4, 5].forEach((n) => wanted.add(n));
  if (page >= total - 3) [total - 4, total - 3, total - 2, total - 1].forEach((n) => wanted.add(n));
  const pages = [...wanted].filter((n) => n >= 1 && n <= total).sort((a, b) => a - b);

  const result: (number | "gap")[] = [];
  pages.forEach((n, index) => {
    const before = pages[index - 1];
    if (before !== undefined && n - before === 2) result.push(n - 1);
    else if (before !== undefined && n - before > 2) result.push("gap");
    result.push(n);
  });
  return result;
}

export default function Pagination({
  page,
  hasNext,
  hasPrevious,
  searchParams,
  count,
  totalPages,
  pageSize,
  pageSizes,
}: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  const [target, setTarget] = useState("");

  const known = count !== undefined && totalPages !== undefined;
  const offersSizes = Boolean(pageSizes && count !== undefined && count > (pageSizes[0] ?? 0));
  if (count === 0) return null;
  if (!hasNext && !hasPrevious && page === 1 && !offersSizes) return null;

  const hrefFor = (targetPage: number) =>
    pathname + hrefWith({ ...searchParams, page: targetPage > 1 ? String(targetPage) : undefined });

  const go = (href: string) => startTransition(() => router.push(href));

  const jump = (event: FormEvent) => {
    event.preventDefault();
    const wanted = Math.round(Number(target));
    if (!totalPages || !Number.isFinite(wanted)) return;
    const clamped = Math.min(Math.max(wanted, 1), totalPages);
    setTarget("");
    if (clamped !== page) go(hrefFor(clamped));
  };

  const changeSize = (size: number) => {
    // Keeps the first row on screen in view: it's on this page of the new size.
    const firstRow = (page - 1) * (pageSize ?? size) + 1;
    const newPage = Math.ceil(firstRow / size);
    go(
      pathname +
        hrefWith({
          ...searchParams,
          page: newPage > 1 ? String(newPage) : undefined,
          page_size: size === pageSizes?.[0] ? undefined : String(size),
        })
    );
  };

  const firstShown = pageSize !== undefined ? (page - 1) * pageSize + 1 : undefined;
  const lastShown = pageSize !== undefined && count !== undefined ? Math.min(page * pageSize, count) : undefined;

  return (
    <nav
      aria-label="التنقل بين الصفحات"
      className={`mt-10 flex flex-col items-center gap-4 lg:flex-row lg:justify-between transition-opacity ${
        pending ? "opacity-70" : ""
      }`}
    >
      <p className="text-sm text-slate-500 font-normal order-2 lg:order-none">
        {known && firstShown !== undefined && lastShown !== undefined ? (
          <>
            عرض{" "}
            <bdi dir="ltr" className="font-bold text-slate-700">
              {NUMBER.format(firstShown)}–{NUMBER.format(lastShown)}
            </bdi>{" "}
            من <span className="font-bold text-slate-700">{NUMBER.format(count)}</span>
          </>
        ) : (
          <>صفحة {page}</>
        )}
      </p>

      <div className="flex items-center gap-1.5">
        {known && (
          <PageButton href={hasPrevious ? hrefFor(1) : null} label="الصفحة الأولى">
            <Chevrons double pointsRight />
          </PageButton>
        )}
        <PageButton href={hasPrevious ? hrefFor(page - 1) : null} label="الصفحة السابقة" wide>
          <Chevrons pointsRight />
          <span className="hidden sm:inline">السابق</span>
        </PageButton>

        {known ? (
          <>
            <ol className="hidden sm:flex items-center gap-1.5">
              {pageWindow(page, totalPages).map((item, index) =>
                item === "gap" ? (
                  <li key={`gap-${index}`} aria-hidden className="w-6 text-center text-slate-400 select-none">
                    …
                  </li>
                ) : (
                  <li key={item}>
                    {item === page ? (
                      <span
                        aria-current="page"
                        className="flex h-10 min-w-10 items-center justify-center rounded-lg bg-navy px-3 font-bold text-white shadow-sm"
                      >
                        {NUMBER.format(item)}
                      </span>
                    ) : (
                      <Link
                        href={hrefFor(item)}
                        aria-label={`صفحة ${item}`}
                        className="relative flex h-10 min-w-10 items-center justify-center rounded-lg border border-line bg-white px-3 font-medium text-slate-700 transition hover:border-navy hover:text-navy"
                      >
                        {NUMBER.format(item)}
                        <PendingMark />
                      </Link>
                    )}
                  </li>
                )
              )}
            </ol>
            <span className="sm:hidden px-2 text-sm font-bold text-slate-700 whitespace-nowrap">
              {NUMBER.format(page)} من {NUMBER.format(totalPages)}
            </span>
          </>
        ) : (
          <span className="px-3 font-bold text-slate-700">{page}</span>
        )}

        <PageButton href={hasNext ? hrefFor(page + 1) : null} label="الصفحة التالية" wide>
          <span className="hidden sm:inline">التالي</span>
          <Chevrons />
        </PageButton>
        {known && (
          <PageButton href={hasNext ? hrefFor(totalPages) : null} label="الصفحة الأخيرة">
            <Chevrons double />
          </PageButton>
        )}
      </div>

      <div className="flex items-center gap-4 text-sm order-3 lg:order-none">
        {pageSizes && offersSizes && (
          <label className="flex items-center gap-2 text-slate-500 font-normal">
            لكل صفحة
            <select
              value={pageSize}
              onChange={(event) => changeSize(Number(event.target.value))}
              className="bg-white border border-line rounded-lg px-2 py-1.5 font-medium text-slate-800 cursor-pointer focus:outline-none focus:ring-2 focus:ring-gold"
            >
              {pageSizes.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </label>
        )}
        {known && totalPages > 5 && (
          <form onSubmit={jump} className="flex items-center gap-2 text-slate-500 font-normal">
            <label htmlFor="page-jump">انتقل إلى</label>
            <input
              id="page-jump"
              type="number"
              inputMode="numeric"
              min={1}
              max={totalPages}
              value={target}
              onChange={(event) => setTarget(event.target.value)}
              placeholder={String(page)}
              className="w-20 bg-white border border-line rounded-lg px-2 py-1.5 text-center font-medium text-slate-800 focus:outline-none focus:ring-2 focus:ring-gold"
            />
            <button
              type="submit"
              disabled={!target}
              className="relative rounded-lg bg-navy px-3 py-1.5 font-bold text-white transition hover:bg-slate-800 disabled:opacity-40"
            >
              <span className={pending ? "invisible" : ""}>اذهب</span>
              {pending && (
                <span className="absolute inset-0 flex items-center justify-center">
                  <Spinner />
                </span>
              )}
            </button>
          </form>
        )}
      </div>
    </nav>
  );
}

function PageButton({
  href,
  label,
  wide = false,
  children,
}: {
  href: string | null;
  label: string;
  wide?: boolean;
  children: ReactNode;
}) {
  const shape = `flex h-10 items-center justify-center gap-1.5 rounded-lg border font-medium ${
    wide ? "min-w-10 px-3" : "w-10"
  }`;
  if (!href) {
    return (
      <span aria-disabled="true" className={`${shape} border-line bg-white text-slate-300 cursor-not-allowed`}>
        {children}
      </span>
    );
  }
  return (
    <Link
      href={href}
      aria-label={label}
      title={label}
      className={`${shape} relative border-line bg-white text-slate-700 transition hover:border-navy hover:text-navy`}
    >
      {children}
      <PendingMark />
    </Link>
  );
}

/** In this right-to-left site "back" points right. */
function Chevrons({ double = false, pointsRight = false }: { double?: boolean; pointsRight?: boolean }) {
  return (
    <svg
      viewBox="0 0 16 16"
      aria-hidden
      className={`size-4 shrink-0 ${pointsRight ? "" : "-scale-x-100"}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {double ? <path d="M4 3.5 8.5 8 4 12.5M8.5 3.5 13 8l-4.5 4.5" /> : <path d="M6 3.5 10.5 8 6 12.5" />}
    </svg>
  );
}
