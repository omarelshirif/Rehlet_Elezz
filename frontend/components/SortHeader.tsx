import Link from "next/link";
import { hrefWith } from "@/lib/list-params";
import PendingMark from "@/components/PendingMark";

interface Props {
  label: string;
  /** The ?sort= name for this column. */
  name: string;
  /** The list's current sort, e.g. "-date". */
  sort: string;
  /** The list's sort when the address has none, which is left out of links. */
  defaultSort: string;
  /** Dates and numbers start newest/highest first, text starts from A. */
  firstDescending?: boolean;
  /** The page's other filters, kept when sorting. */
  keep: Record<string, string | undefined>;
  className?: string;
}

/** A table heading that sorts by its column: the first click sorts it, the next one reverses it. */
export default function SortHeader({
  label,
  name,
  sort,
  defaultSort,
  firstDescending = false,
  keep,
  className = "",
}: Props) {
  const active = sort.replace(/^-/, "") === name;
  const descending = active && sort.startsWith("-");
  const next = active ? (descending ? name : `-${name}`) : firstDescending ? `-${name}` : name;
  // Starting over from page 1, since the old page number means different rows now. With
  // nothing left to keep the link is a bare "?": an empty one would lead to the address as
  // it is, sort and all.
  const href = hrefWith({ ...keep, sort: next === defaultSort ? undefined : next, page: undefined }) || "?";

  return (
    <th
      className={`p-0 ${className}`}
      aria-sort={active ? (descending ? "descending" : "ascending") : undefined}
    >
      <Link
        href={href}
        scroll={false}
        title={`ترتيب حسب ${label}`}
        className={`group flex items-center gap-1.5 p-4 whitespace-nowrap transition-colors hover:text-navy ${
          active ? "text-navy font-bold" : ""
        }`}
      >
        {label}
        <span className="relative inline-flex w-4 justify-center">
          <SortArrows active={active} descending={descending} />
          <PendingMark background="bg-slate-100" />
        </span>
      </Link>
    </th>
  );
}

function SortArrows({ active, descending }: { active: boolean; descending: boolean }) {
  const dim = "opacity-25 group-hover:opacity-50";
  return (
    <svg viewBox="0 0 10 14" aria-hidden className="w-2.5 h-3.5 shrink-0">
      <path d="M5 1 9 5.5H1z" fill="currentColor" className={active && !descending ? "" : dim} />
      <path d="M5 13 1 8.5h8z" fill="currentColor" className={active && descending ? "" : dim} />
    </svg>
  );
}
