"use client";

import { FormField } from "@/components/EmployeeFormNotes";
import type { StaffMember } from "@/lib/types";

/** What a request can say beyond who, what and where; each is optional. */
export interface RequestExtras {
  min_price: string;
  max_price: string;
  min_rooms: string;
  min_bathrooms: string;
  min_livings: string;
  staff_notes: string;
  assigned_to: string;
}

// The two answers of "الموظف المسؤول" that are not a staff member's id.
export const ASSIGN_TO_ME = "";
export const ASSIGN_TO_NOBODY = "none";

const BUDGET = [
  { name: "min_price", label: "أقل ميزانية (ريال)" },
  { name: "max_price", label: "أعلى ميزانية (ريال)" },
] as const;
// The least a customer wants of each, as the edit form names them.
const LEAST_WANTED = [
  { name: "min_rooms", label: "أقل عدد غرف" },
  { name: "min_bathrooms", label: "أقل عدد دورات مياه" },
  { name: "min_livings", label: "أقل عدد صالات" },
] as const;

interface Props {
  values: RequestExtras;
  onChange: (field: keyof RequestExtras, value: string) => void;
  /** Who a request can be assigned to. */
  staff: StaffMember[];
}

/** The optional half of the staff's "add a request" form: the budget's two ends, the least
 * rooms wanted, the staff's own notes and who takes the request. */
export default function EmployeeRequestExtras({ values, onChange, staff }: Props) {
  const numberField = ({ name, label }: (typeof BUDGET | typeof LEAST_WANTED)[number]) => (
    <FormField key={name} id={name} label={label}>
      <input
        id={name}
        type="number"
        min={0}
        value={values[name]}
        onChange={(e) => onChange(name, e.target.value)}
        className="field w-full"
      />
    </FormField>
  );

  return (
    <>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">{BUDGET.map(numberField)}</div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">{LEAST_WANTED.map(numberField)}</div>

      <FormField id="staff_notes" label="ملاحظات (للموظفين فقط)">
        <textarea
          id="staff_notes"
          rows={3}
          value={values.staff_notes}
          onChange={(e) => onChange("staff_notes", e.target.value)}
          className="field w-full"
        />
      </FormField>

      <FormField id="assigned_to" label="الموظف المسؤول">
        <select
          id="assigned_to"
          value={values.assigned_to}
          onChange={(e) => onChange("assigned_to", e.target.value)}
          className="field w-full md:w-1/2"
        >
          <option value={ASSIGN_TO_ME}>أنا (من يضيف الطلب)</option>
          {staff.map((member) => (
            <option key={member.id} value={String(member.id)}>
              {member.name}
            </option>
          ))}
          <option value={ASSIGN_TO_NOBODY}>غير مسند</option>
        </select>
      </FormField>
    </>
  );
}
