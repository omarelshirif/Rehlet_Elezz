"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { firstFieldError } from "@/lib/api";
import MultiPicker from "@/components/MultiPicker";
import { FormField, SESSION_ENDED_STATUS, SessionEndedNote } from "@/components/EmployeeFormNotes";
import EmployeeRequestExtras, { ASSIGN_TO_ME, ASSIGN_TO_NOBODY, type RequestExtras } from "@/components/EmployeeRequestExtras";
import EmployeeTypeSelect, { firstTypeChoice } from "@/components/EmployeeTypeSelect";
import type { RequestFormOptions, StaffMember } from "@/lib/types";

interface FormState extends RequestExtras {
  customer_name: string;
  customer_phone: string;
  purpose: string;
  property_category: string;
  property_type: string;
  region: string;
  city: string;
  district: string;
  area: string;
}

const DEFAULT_CITY = "الرياض";

/** The form as it opens: the menus arrive with the page, so nothing chosen is replaced later. */
function initialState(options: RequestFormOptions): FormState {
  const city = options.cities.find((item) => item.name === DEFAULT_CITY) ?? options.cities[0];
  return {
    customer_name: "",
    customer_phone: "",
    purpose: "بيع",
    ...firstTypeChoice(options),
    region: city?.region || options.regions[0] || "منطقة الرياض",
    city: city?.name ?? DEFAULT_CITY,
    district: "",
    min_price: "",
    max_price: "",
    area: "",
    min_rooms: "",
    min_bathrooms: "",
    min_livings: "",
    staff_notes: "",
    assigned_to: ASSIGN_TO_ME,
  };
}

const numberOrNothing = (text: string): number | undefined => (text.trim() === "" ? undefined : Number(text));

/** What Django gets: an empty optional field is left out, so the request keeps "nobody said". */
function requestBody(form: FormState): Record<string, unknown> {
  const { min_price, max_price, area, min_rooms, min_bathrooms, min_livings, staff_notes, assigned_to, ...asked } = form;
  return {
    ...asked,
    min_price: numberOrNothing(min_price),
    max_price: numberOrNothing(max_price),
    area: area.trim() || undefined,
    min_rooms: numberOrNothing(min_rooms),
    min_bathrooms: numberOrNothing(min_bathrooms),
    min_livings: numberOrNothing(min_livings),
    staff_notes: staff_notes.trim() || undefined,
    // Left out, the request goes to whoever adds it; null leaves it with nobody.
    ...(assigned_to === ASSIGN_TO_ME ? {} : { assigned_to: assigned_to === ASSIGN_TO_NOBODY ? null : Number(assigned_to) }),
  };
}

type Problem = { kind: "none" } | { kind: "message"; text: string } | { kind: "session" };

interface Props {
  options: RequestFormOptions;
  /** Who a request can be assigned to. */
  staff: StaffMember[];
}

export default function EmployeeRequestForm({ options, staff }: Props) {
  const router = useRouter();
  const [form, setForm] = useState<FormState>(() => initialState(options));
  const [loading, setLoading] = useState(false);
  const [problem, setProblem] = useState<Problem>({ kind: "none" });

  const update = (field: keyof FormState, value: string) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.district) {
      setProblem({ kind: "message", text: "اختر حيًّا واحدًا على الأقل." });
      return;
    }
    setLoading(true);
    setProblem({ kind: "none" });
    try {
      const res = await fetch("/api/employee/requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(requestBody(form)),
      });
      if (!res.ok) {
        const data: unknown = await res.json().catch(() => null);
        const detail =
          typeof data === "object" && data !== null && "detail" in data && typeof data.detail === "string"
            ? data.detail
            : null;
        setProblem(
          res.status === SESSION_ENDED_STATUS
            ? { kind: "session" }
            : { kind: "message", text: firstFieldError(data) || detail || "تعذر إضافة الطلب، تحقق من البيانات." }
        );
        setLoading(false);
        return;
      }
      router.push("/employee/requests");
      router.refresh();
    } catch {
      setProblem({ kind: "message", text: "تعذر الاتصال بالخادم، حاول مرة أخرى." });
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="card p-6 flex flex-col gap-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <FormField id="customer_name" label="اسم العميل">
          <input
            id="customer_name"
            type="text"
            required
            autoComplete="off"
            value={form.customer_name}
            onChange={(e) => update("customer_name", e.target.value)}
            className="field w-full"
          />
        </FormField>
        <FormField id="customer_phone" label="رقم الجوال">
          <input
            id="customer_phone"
            type="tel"
            required
            dir="ltr"
            autoComplete="off"
            placeholder="05XXXXXXXX"
            value={form.customer_phone}
            onChange={(e) => update("customer_phone", e.target.value)}
            className="field w-full text-end"
          />
        </FormField>
      </div>

      <fieldset>
        <legend className="block text-sm font-medium text-slate-600 mb-1">الغرض</legend>
        <div className="flex gap-3">
          {["بيع", "إيجار"].map((p) => (
            <label
              key={p}
              className={`flex-1 text-center border-2 rounded-lg py-2.5 font-medium cursor-pointer transition has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-gold ${
                form.purpose === p
                  ? "border-gold bg-amber-50 text-navy"
                  : "border-line text-slate-500"
              }`}
            >
              <input
                type="radio"
                name="purpose"
                value={p}
                checked={form.purpose === p}
                onChange={(e) => update("purpose", e.target.value)}
                className="sr-only"
              />
              {p === "بيع" ? "شراء" : p}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <FormField id="property_type" label="نوع العقار">
          <EmployeeTypeSelect
            id="property_type"
            options={options}
            value={form.property_type}
            onChange={(choice) => setForm((prev) => ({ ...prev, ...choice }))}
          />
        </FormField>
        <FormField id="area" label="المساحة المطلوبة (م²)">
          <input
            id="area"
            type="text"
            placeholder="مثل 300 أو 200 - 300"
            value={form.area}
            onChange={(e) => update("area", e.target.value)}
            className="field w-full"
          />
        </FormField>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <FormField id="region" label="المنطقة">
          <select
            id="region"
            required
            value={form.region}
            onChange={(e) => update("region", e.target.value)}
            className="field w-full"
          >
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
            required
            value={form.city}
            onChange={(e) => {
              const city = options.cities.find((item) => item.name === e.target.value);
              // Districts belong to their city, so the chosen ones start over.
              setForm((prev) => ({
                ...prev,
                city: e.target.value,
                region: city?.region || prev.region,
                district: "",
              }));
            }}
            className="field w-full"
          >
            {options.cities.map((city) => (
              <option key={city.name} value={city.name}>
                {city.name}
              </option>
            ))}
          </select>
        </FormField>
      </div>

      <FormField id="district" label="الأحياء (يمكن اختيار أكثر من حي)">
        <MultiPicker
          id="district"
          value={form.district}
          options={options.districts[form.city] ?? []}
          onChange={(value) => update("district", value)}
        />
      </FormField>

      <EmployeeRequestExtras values={form} onChange={update} staff={staff} />

      {problem.kind === "message" && (
        <p role="alert" className="text-red-600 font-medium text-sm">
          {problem.text}
        </p>
      )}
      {problem.kind === "session" && <SessionEndedNote />}

      <button
        type="submit"
        disabled={loading}
        className="btn btn-primary btn-lg mt-2"
      >
        {loading ? "جارِ الحفظ..." : "حفظ الطلب"}
      </button>
    </form>
  );
}
