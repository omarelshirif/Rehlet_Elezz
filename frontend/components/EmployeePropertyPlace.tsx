"use client";

import { FormField } from "@/components/EmployeeFormNotes";
import type { RequestFormOptions } from "@/lib/types";

/** Where a listing is. */
export interface PropertyPlace {
  region: string;
  city: string;
  district: string;
  street: string;
}

interface Props {
  options: RequestFormOptions;
  values: PropertyPlace;
  onChange: (changes: Partial<PropertyPlace>) => void;
}

const INPUT = "field w-full";

/** Region, city, district and street of the "add a listing" form. The cities and districts
 * are the ones the request forms choose from, so a listing and the requests for its district
 * spell the district the same way. */
export default function EmployeePropertyPlace({ options, values, onChange }: Props) {
  const districts = options.districts[values.city] ?? [];

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      <FormField id="region" label="المنطقة">
        <select id="region" value={values.region} onChange={(e) => onChange({ region: e.target.value })} className={INPUT}>
          {options.regions.map((region) => (
            <option key={region} value={region}>
              {region}
            </option>
          ))}
        </select>
      </FormField>
      <FormField id="city" label="المدينة">
        <select
          id="city"
          value={values.city}
          onChange={(e) => {
            const city = options.cities.find((item) => item.name === e.target.value);
            // A district belongs to its city, so the chosen one starts over.
            onChange({ city: e.target.value, region: city?.region || values.region, district: "" });
          }}
          className={INPUT}
        >
          {options.cities.map((city) => (
            <option key={city.name} value={city.name}>
              {city.name}
            </option>
          ))}
        </select>
      </FormField>
      <FormField id="district" label="الحي">
        {districts.length > 0 ? (
          <select id="district" value={values.district} onChange={(e) => onChange({ district: e.target.value })} className={INPUT}>
            <option value="">اختر الحي</option>
            {districts.map((district) => (
              <option key={district} value={district}>
                {district}
              </option>
            ))}
          </select>
        ) : (
          // A city nothing is listed in yet has no districts to choose from.
          <input
            id="district"
            type="text"
            value={values.district}
            onChange={(e) => onChange({ district: e.target.value })}
            className={INPUT}
          />
        )}
      </FormField>
      <FormField id="street" label="الشارع">
        <input
          id="street"
          type="text"
          value={values.street}
          onChange={(e) => onChange({ street: e.target.value })}
          className={INPUT}
        />
      </FormField>
    </div>
  );
}
