"use client";

import { usePathname, useRouter } from "next/navigation";
import { useTransition } from "react";
import { hrefWith } from "@/lib/list-params";
import { Spinner } from "@/components/PendingMark";

interface Props {
  /** The ?name= this menu sets; its empty choice takes the name out of the address. */
  name: string;
  label: string;
  value: string;
  options: readonly { value: string; label: string }[];
  /** The page's other choices, kept when this one changes. */
  keep: Record<string, string | undefined>;
}

/** A menu that narrows the page it is on by one value in the address. */
export default function EmployeeParamSelect({ name, label, value, options, keep }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  const choose = (next: string) => {
    startTransition(() => {
      router.push(pathname + hrefWith({ ...keep, [name]: next || undefined }).replace(/^\?$/, ""), { scroll: false });
    });
  };

  return (
    <label className="flex items-center gap-2 text-sm font-medium text-slate-600">
      <span className="whitespace-nowrap">{label}</span>
      <select value={value} onChange={(event) => choose(event.target.value)} className="field py-1.5 text-sm">
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <span aria-hidden className={`inline-flex transition-opacity ${pending ? "opacity-100" : "opacity-0"}`}>
        <Spinner className="text-navy" />
      </span>
    </label>
  );
}
