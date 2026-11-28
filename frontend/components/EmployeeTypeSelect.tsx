"use client";

import { PROPERTY_TYPE_CHOICES, type RequestFormOptions } from "@/lib/types";

// Types that are none of the ten kinds ("عقار", "بلك"): a request for the whole group would fit nothing.
const OTHER_KINDS = "أخرى";

export interface TypeChoice {
  property_type: string;
  property_category: string;
}

/** The first choice the menu offers: what the form opens on. */
export function firstTypeChoice(options: RequestFormOptions): TypeChoice {
  const first = options.type_categories?.[0];
  if (first) {
    const whole = first.value !== OTHER_KINDS || first.types.length === 0;
    return { property_type: whole ? first.value : (first.types[0] ?? first.value), property_category: first.value };
  }
  // An API from before the kinds: our own listings' types, or the ten kinds on an empty platform.
  const ownType = options.property_types[0];
  return { property_type: ownType ?? PROPERTY_TYPE_CHOICES[0], property_category: ownType ? "" : PROPERTY_TYPE_CHOICES[0] };
}

interface Props {
  id: string;
  options: RequestFormOptions;
  value: string;
  onChange: (choice: TypeChoice) => void;
}

/** "نوع العقار" for a request: the ten broad kinds, each with the types our listings have
 * under it, instead of seventy types in one run. Choosing a kind asks for any of its types. */
export default function EmployeeTypeSelect({ id, options, value, onChange }: Props) {
  const groups = options.type_categories ?? [];
  if (groups.length === 0) {
    const types = options.property_types.length > 0 ? options.property_types : PROPERTY_TYPE_CHOICES;
    return (
      <select
        id={id}
        value={value}
        onChange={(e) => onChange({ property_type: e.target.value, property_category: options.property_types.length > 0 ? "" : e.target.value })}
        className="field w-full"
      >
        {types.map((choice) => (
          <option key={choice} value={choice}>
            {choice}
          </option>
        ))}
      </select>
    );
  }

  const categoryOf = (type: string) => groups.find((group) => group.value === type || group.types.includes(type))?.value ?? "";

  return (
    <select
      id={id}
      value={value}
      onChange={(e) => onChange({ property_type: e.target.value, property_category: categoryOf(e.target.value) })}
      className="field w-full"
    >
      {groups.map((group) => (
        <optgroup key={group.value} label={group.value}>
          {group.value !== OTHER_KINDS && <option value={group.value}>{group.value} (أي نوع منها)</option>}
          {group.types
            // A kind and a type can share a name ("دور"): the kind's own line stands for both.
            .filter((type) => type !== group.value)
            .map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
        </optgroup>
      ))}
    </select>
  );
}
