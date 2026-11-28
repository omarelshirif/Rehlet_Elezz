"use client";

import { FormField } from "@/components/EmployeeFormNotes";
import type { StaffMember } from "@/lib/types";

/** What a new listing can carry beyond its basics, as the edit form names them; each is optional. */
export interface PropertyExtras {
  license_number: string;
  location_url: string;
  advertiser_name: string;
  advertiser_phone: string;
  agent_name: string;
  agent_phone: string;
  manager: string;
  features: string;
}

export const NO_PROPERTY_EXTRAS: PropertyExtras = {
  license_number: "",
  location_url: "",
  advertiser_name: "",
  advertiser_phone: "",
  agent_name: "",
  agent_phone: "",
  manager: "",
  features: "",
};

// The same names the edit form gives them, so a field is found under one name in both.
export const PROPERTY_EXTRA_LABELS: Record<keyof PropertyExtras, string> = {
  license_number: "رقم ترخيص الإعلان",
  location_url: "رابط الموقع على الخريطة",
  advertiser_name: "اسم المعلن / الشركة",
  advertiser_phone: "جوال المعلن",
  agent_name: "اسم الشخص المسؤول",
  agent_phone: "جوال الشخص المسؤول",
  manager: "الموظف المسؤول",
  features: "المميزات",
};

const PEOPLE = ["advertiser_name", "advertiser_phone", "agent_name", "agent_phone"] as const;

interface Props {
  values: PropertyExtras;
  onChange: (field: keyof PropertyExtras, value: string) => void;
  /** Who a listing can be assigned to. */
  staff: StaffMember[];
}

/** The optional half of the staff's "add a listing" form: the advert's licence, where it is
 * on the map, who advertises it and who answers for it, and the employee in charge. */
export default function EmployeePropertyExtras({ values, onChange, staff }: Props) {
  const textInput = (field: keyof PropertyExtras, phone = false) => (
    <input
      id={field}
      type={phone ? "tel" : "text"}
      // Numbers and addresses read left to right inside the Arabic form.
      dir={phone || field === "location_url" ? "ltr" : undefined}
      placeholder={phone ? "05XXXXXXXX" : field === "location_url" ? "https://maps.app.goo.gl/..." : undefined}
      value={values[field]}
      onChange={(e) => onChange(field, e.target.value)}
      className={`field w-full ${phone || field === "location_url" ? "text-end" : ""}`}
    />
  );

  return (
    <>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <FormField id="license_number" label={PROPERTY_EXTRA_LABELS.license_number}>
          {textInput("license_number")}
        </FormField>
        <FormField id="location_url" label={PROPERTY_EXTRA_LABELS.location_url}>
          {textInput("location_url")}
        </FormField>
        {PEOPLE.map((field) => (
          <FormField key={field} id={field} label={PROPERTY_EXTRA_LABELS[field]}>
            {textInput(field, field.endsWith("_phone"))}
          </FormField>
        ))}
        <FormField id="manager" label={PROPERTY_EXTRA_LABELS.manager}>
          <select id="manager" value={values.manager} onChange={(e) => onChange("manager", e.target.value)} className="field w-full">
            <option value="">غير مسند</option>
            {staff.map((member) => (
              <option key={member.id} value={String(member.id)}>
                {member.name}
              </option>
            ))}
          </select>
        </FormField>
      </div>

      <FormField id="features" label={PROPERTY_EXTRA_LABELS.features}>
        <textarea
          id="features"
          rows={3}
          value={values.features}
          onChange={(e) => onChange("features", e.target.value)}
          className="field w-full"
        />
      </FormField>
    </>
  );
}
