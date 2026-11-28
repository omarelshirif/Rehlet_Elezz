"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import EmployeeFilePicker from "@/components/EmployeeFilePicker";
import { FormField, PriceHint, SESSION_ENDED_STATUS, SessionEndedNote } from "@/components/EmployeeFormNotes";
import EmployeePropertyPlace, { type PropertyPlace } from "@/components/EmployeePropertyPlace";
import EmployeePropertyExtras, {
  NO_PROPERTY_EXTRAS,
  PROPERTY_EXTRA_LABELS,
  type PropertyExtras,
} from "@/components/EmployeePropertyExtras";
import { PROPERTY_TYPE_CHOICES, type RequestFormOptions, type StaffMember } from "@/lib/types";

interface FormState extends PropertyExtras, PropertyPlace {
  title: string;
  purpose: string;
  property_type: string;
  property_category: string;
  price_display: string;
  area: string;
  rooms: string;
  bathrooms: string;
  livings: string;
  age: string;
  description: string;
  is_agency_property: boolean;
}

const DEFAULT_CITY = "الرياض";
const INPUT = "field w-full";

function initialState(options: RequestFormOptions): FormState {
  const city = options.cities.find((item) => item.name === DEFAULT_CITY) ?? options.cities[0];
  return {
    title: "",
    purpose: "للبيع",
    property_type: PROPERTY_TYPE_CHOICES[0],
    property_category: PROPERTY_TYPE_CHOICES[0],
    region: city?.region || options.regions[0] || "منطقة الرياض",
    city: city?.name ?? DEFAULT_CITY,
    district: "",
    street: "",
    price_display: "",
    area: "",
    rooms: "",
    bathrooms: "",
    livings: "",
    age: "",
    description: "",
    is_agency_property: true,
    ...NO_PROPERTY_EXTRAS,
  };
}

type Problem = { kind: "none" } | { kind: "message"; text: string } | { kind: "session" };

// DRF reports errors per field, e.g. {images: ["..."]}. Two of the optional fields are phone
// numbers with the same message, so those errors are named by their field.
function firstError(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  const [field, value] = Object.entries(data)[0] ?? [];
  if (!Array.isArray(value) || typeof value[0] !== "string") return null;
  const label = field && field in PROPERTY_EXTRA_LABELS ? PROPERTY_EXTRA_LABELS[field as keyof PropertyExtras] : null;
  return label ? `${label}: ${value[0]}` : value[0];
}

/** The "add a listing" form. Its cities and districts are the ones the request forms choose
 * from, so a listing and the requests for its district spell the district the same way. */
export default function EmployeePropertyForm({ options, staff }: { options: RequestFormOptions; staff: StaffMember[] }) {
  const router = useRouter();
  const [form, setForm] = useState<FormState>(() => initialState(options));
  const [images, setImages] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const [problem, setProblem] = useState<Problem>({ kind: "none" });

  const update = <K extends keyof FormState>(field: K, value: FormState[K]) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const numberInput = (field: "area" | "rooms" | "bathrooms" | "livings") => (
    <input
      id={field}
      type="number"
      min={0}
      value={form[field]}
      onChange={(e) => update(field, e.target.value)}
      className={INPUT}
    />
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setProblem({ kind: "none" });

    const formData = new FormData();
    Object.entries(form).forEach(([key, value]) => {
      formData.append(key, String(value));
    });
    images.forEach((file) => formData.append("images", file));

    try {
      const res = await fetch("/api/employee/properties", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        setProblem(
          res.status === SESSION_ENDED_STATUS
            ? { kind: "session" }
            : {
                kind: "message",
                text: firstError(await res.json().catch(() => null)) || "تعذر إضافة العقار، تحقق من البيانات.",
              }
        );
        setLoading(false);
        return;
      }
      const created: { id: number } = await res.json();
      router.push(`/employee/properties/${created.id}`);
      router.refresh();
    } catch {
      setProblem({ kind: "message", text: "تعذر الاتصال بالخادم، حاول مرة أخرى." });
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="card p-6 flex flex-col gap-4">
      <FormField id="title" label="عنوان العقار">
        <input
          id="title"
          type="text"
          required
          value={form.title}
          onChange={(e) => update("title", e.target.value)}
          className={INPUT}
        />
      </FormField>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <FormField id="purpose" label="الغرض">
          <select id="purpose" value={form.purpose} onChange={(e) => update("purpose", e.target.value)} className={INPUT}>
            <option value="للبيع">للبيع</option>
            <option value="للإيجار">للإيجار</option>
          </select>
        </FormField>
        <FormField id="is_agency_property" label="مصدر العقار">
          <select
            id="is_agency_property"
            value={form.is_agency_property ? "true" : "false"}
            onChange={(e) => update("is_agency_property", e.target.value === "true")}
            className={INPUT}
          >
            <option value="true">عقار الوكالة</option>
            <option value="false">عقار عميل</option>
          </select>
        </FormField>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <FormField id="property_type" label="نوع العقار">
          <select
            id="property_type"
            value={form.property_type}
            onChange={(e) => {
              update("property_type", e.target.value);
              update("property_category", e.target.value);
            }}
            className={INPUT}
          >
            {PROPERTY_TYPE_CHOICES.map((choice) => (
              <option key={choice} value={choice}>
                {choice}
              </option>
            ))}
          </select>
        </FormField>
      </div>

      <EmployeePropertyPlace
        options={options}
        values={form}
        onChange={(changes) => setForm((prev) => ({ ...prev, ...changes }))}
      />

      <FormField id="price_display" label="السعر">
        <input
          id="price_display"
          type="text"
          inputMode="numeric"
          required
          value={form.price_display}
          onChange={(e) => update("price_display", e.target.value)}
          className="field w-full md:w-1/2"
        />
        <PriceHint value={form.price_display} />
      </FormField>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <FormField id="area" label="المساحة (م²)">
          {numberInput("area")}
        </FormField>
        <FormField id="rooms" label="الغرف">
          {numberInput("rooms")}
        </FormField>
        <FormField id="bathrooms" label="دورات المياه">
          {numberInput("bathrooms")}
        </FormField>
        <FormField id="livings" label="الصالات">
          {numberInput("livings")}
        </FormField>
        <FormField id="age" label="عمر العقار">
          <input id="age" type="text" value={form.age} onChange={(e) => update("age", e.target.value)} className={INPUT} />
        </FormField>
      </div>

      <FormField id="description" label="الوصف">
        <textarea
          id="description"
          rows={4}
          value={form.description}
          onChange={(e) => update("description", e.target.value)}
          className={INPUT}
        />
      </FormField>

      <EmployeePropertyExtras values={form} onChange={update} staff={staff} />

      <FormField id="images" label="صور العقار">
        <EmployeeFilePicker
          id="images"
          accept="image/jpeg,image/png,image/webp"
          buttonLabel="اختيار الصور"
          note={images.length > 0 ? `تم اختيار ${images.length} صورة` : "لم تُختر صور بعد"}
          onPick={setImages}
        />
        <p className="text-xs text-slate-500 font-normal mt-1">
          حتى 20 صورة، وبحد أقصى 10 ميجا للصورة (JPG أو PNG أو WEBP)
        </p>
      </FormField>

      {problem.kind === "message" && (
        <p role="alert" className="text-red-600 font-medium text-sm break-words">
          {problem.text}
        </p>
      )}
      {problem.kind === "session" && <SessionEndedNote />}

      <button type="submit" disabled={loading} className="btn btn-primary btn-lg mt-2">
        {loading ? "جارِ الحفظ..." : "حفظ العقار"}
      </button>
    </form>
  );
}
