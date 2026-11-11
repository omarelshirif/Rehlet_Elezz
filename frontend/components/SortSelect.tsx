"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import { hrefWith } from "@/lib/list-params";
import { Spinner } from "@/components/PendingMark";

export interface SortOption {
  value: string;
  label: string;
}

interface Props {
  options: readonly SortOption[];
  /** The current sort; the first option is the list's default and stays out of the address. */
  sort: string;
  /** The page's other filters, kept when sorting. */
  keep: Record<string, string | undefined>;
}

/** "Sort by" for lists shown as cards, where there are no column headings to click. */
export default function SortSelect({ options, sort, keep }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  const defaultSort = options[0]?.value;

  const choose = (value: string) => {
    startTransition(() => {
      router.push(pathname + hrefWith({ ...keep, sort: value === defaultSort ? undefined : value, page: undefined }), {
        scroll: false,
      });
    });
  };

  return (
    <label className="flex items-center gap-2 text-sm font-medium text-slate-600">
      <span className="whitespace-nowrap">ترتيب حسب</span>
      <span className="relative">
        <select
          value={sort}
          onChange={(event) => choose(event.target.value)}
          className="appearance-none bg-white border border-line rounded-lg ps-3 pe-9 py-2 font-medium text-slate-800 cursor-pointer hover:border-slate-400 focus:outline-none focus:ring-2 focus:ring-gold"
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <span className="pointer-events-none absolute inset-y-0 end-3 flex items-center text-slate-400">
          {pending ? <Spinner className="text-navy" /> : <ChevronDown />}
        </span>
      </span>
    </label>
  );
}

function ChevronDown() {
  return (
    <svg viewBox="0 0 12 12" aria-hidden className="size-3">
      <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
