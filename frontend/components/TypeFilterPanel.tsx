"use client";

import { useState } from "react";
import { MenuActions } from "@/components/FilterMenu";
import type { FilterOption, PropertyCategoryOption } from "@/lib/types";

const NUMBER = new Intl.NumberFormat("en-US");
const ROW = "flex flex-1 cursor-pointer items-center gap-3 rounded-lg px-2 py-2 text-sm hover:bg-slate-50";

interface Props {
  categories: readonly PropertyCategoryOption[];
  chosenCategories: readonly string[];
  chosenTypes: readonly string[];
  onApply: (categories: string[], types: string[]) => void;
}

function toggled(set: ReadonlySet<string>, value: string, on: boolean): Set<string> {
  const next = new Set(set);
  if (on) next.add(value);
  else next.delete(value);
  return next;
}

const namesOf = (options: readonly FilterOption[]) => options.map((option) => option.value);

/**
 * The kinds of property, the way a visitor names them ("فلل وقصور"), each opening onto the
 * types listings really carry ("فيلا", "قصر", "فيلا دوبلكس"). A tick on a kind takes all of it;
 * a tick inside takes that type alone. Everything ticked is wanted: any one of them is enough.
 */
export default function TypeFilterPanel({ categories, chosenCategories, chosenTypes, onApply }: Props) {
  const [whole, setWhole] = useState<ReadonlySet<string>>(() => new Set(chosenCategories));
  const [types, setTypes] = useState<ReadonlySet<string>>(() => new Set(chosenTypes));
  // A kind with types chosen inside it starts open, so its ticks are seen.
  const [unfolded, setUnfolded] = useState<ReadonlySet<string>>(
    () => new Set(categories.filter((kind) => kind.types.some((type) => chosenTypes.includes(type.value))).map((kind) => kind.value)),
  );
  const [search, setSearch] = useState("");
  const wanted = search.trim();

  const toggleKind = (kind: PropertyCategoryOption) => {
    // Either way its types stop being ticked one by one: the kind now speaks for them all, or
    // none of it is wanted.
    setTypes((now) => new Set([...now].filter((value) => !namesOf(kind.types).includes(value))));
    setWhole((now) => toggled(now, kind.value, !now.has(kind.value)));
  };

  const toggleType = (kind: PropertyCategoryOption, type: string) => {
    if (whole.has(kind.value)) {
      // One type taken out of a whole kind: the rest of the kind stays, each type by its name.
      setWhole((now) => toggled(now, kind.value, false));
      setTypes((now) => new Set([...now, ...namesOf(kind.types).filter((value) => value !== type)]));
    } else {
      setTypes((now) => toggled(now, type, !now.has(type)));
    }
  };

  const apply = () => {
    if (whole.size === 0 || types.size === 0) return onApply([...whole], [...types]);
    // The list takes a kind and a type together as "both", and the ticks here mean "either":
    // so beside single types, a whole kind is sent as the types it has.
    const ofKinds = categories.filter((kind) => whole.has(kind.value)).flatMap((kind) => namesOf(kind.types));
    onApply([], [...new Set([...types, ...ofKinds])]);
  };

  const shown = categories
    .map((kind) => {
      if (!wanted || kind.value.includes(wanted)) return { kind, types: kind.types, open: unfolded.has(kind.value) };
      // Found by one of its types: shown open, on what was searched for.
      return { kind, types: kind.types.filter((type) => type.value.includes(wanted)), open: true };
    })
    .filter((row) => !wanted || row.kind.value.includes(wanted) || row.types.length > 0);

  return (
    <>
      <input
        type="search"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        placeholder="ابحث عن نوع"
        aria-label="ابحث عن نوع"
        className="field mb-3 w-full text-sm"
      />
      <ul className="-mx-1 max-h-64 overflow-y-auto">
        {shown.map(({ kind, types: kindTypes, open }) => {
          const tickedInside = kind.types.filter((type) => types.has(type.value)).length;
          // A kind with one type of its own name has nothing to open onto.
          const opens = kind.types.length > 1 || kind.types[0]?.value !== kind.value;
          return (
            <li key={kind.value}>
              <div className="flex items-center gap-1">
                <label className={ROW}>
                  <input
                    type="checkbox"
                    checked={whole.has(kind.value)}
                    onChange={() => toggleKind(kind)}
                    className="size-4 accent-navy"
                  />
                  <span className="flex-1 font-medium text-slate-800">{kind.value}</span>
                  {tickedInside > 0 && <span className="badge badge-gold-soft">{tickedInside}</span>}
                  <span className="text-xs text-slate-500">{NUMBER.format(kind.count)}</span>
                </label>
                {opens && (
                  <button
                    type="button"
                    aria-expanded={open}
                    aria-label={`أنواع ${kind.value}`}
                    onClick={() => setUnfolded((now) => toggled(now, kind.value, !now.has(kind.value)))}
                    className="flex size-9 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-navy"
                  >
                    <svg viewBox="0 0 12 12" aria-hidden className={`size-3 transition-transform ${open ? "rotate-180" : ""}`}>
                      <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                    </svg>
                  </button>
                )}
              </div>
              {opens && open && (
                <ul className="mb-1 ms-4 border-s border-line ps-2">
                  {kindTypes.map((type) => (
                    <li key={type.value} className="flex">
                      <label className={ROW}>
                        <input
                          type="checkbox"
                          checked={whole.has(kind.value) || types.has(type.value)}
                          onChange={() => toggleType(kind, type.value)}
                          className="size-4 accent-navy"
                        />
                        <span className="flex-1 text-slate-700">{type.value}</span>
                        <span className="text-xs text-slate-500">{NUMBER.format(type.count)}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
        {shown.length === 0 && <li className="px-2 py-4 text-center text-sm text-slate-500">لا توجد نتائج</li>}
      </ul>
      <MenuActions
        onClear={() => {
          setWhole(new Set());
          setTypes(new Set());
        }}
        onApply={apply}
      />
    </>
  );
}
