"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { PROPERTY_TYPE_CHOICES } from "@/lib/types";

interface FormState {
  title: string;
  purpose: string;
  property_type: string;
  property_category: string;
  region: string;
  city: string;
  district: string;
  price_display: string;
  area: string;
  rooms: string;
  bathrooms: string;
  age: string;
  description: string;
  is_agency_property: boolean;
}

const initialState: FormState = {
  title: "",
  purpose: "للبيع",
  property_type: PROPERTY_TYPE_CHOICES[0],
  property_category: PROPERTY_TYPE_CHOICES[0],
  region: "منطقة الرياض",
  city: "الرياض",
  district: "",
  price_display: "",
  area: "",
  rooms: "",
  bathrooms: "",
  age: "",
  description: "",
  is_agency_property: true,
};

export default function NewPropertyPage() {
  const router = useRouter();
  const [form, setForm] = useState<FormState>(initialState);
  const [images, setImages] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const update = <K extends keyof FormState>(field: K, value: FormState[K]) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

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
        const data = await res.json().catch(() => ({}));
        const firstError = Object.values(data as Record<string, unknown>)[0];
        setError(
          (Array.isArray(firstError) && typeof firstError[0] === "string" && firstError[0]) ||
            "تعذر إضافة العقار، تحقق من البيانات."
        );
        setLoading(false);
        return;
      }
      const created = await res.json();
      router.push(`/employee/properties/${created.id}`);
      router.refresh();
    } catch {
      setError("حدث خطأ غير متوقع.");
      setLoading(false);
    }
  };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-3xl mx-auto">
        <h1 className="text-2xl font-bold text-navy mb-6">إضافة عقار جديد</h1>

        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-xl shadow-sm border border-line p-6 flex flex-col gap-4"
        >
          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              عنوان العقار
            </label>
            <input
              type="text"
              required
              value={form.title}
              onChange={(e) => update("title", e.target.value)}
              className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                الغرض
              </label>
              <select
                value={form.purpose}
                onChange={(e) => update("purpose", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              >
                <option value="للبيع">للبيع</option>
                <option value="للإيجار">للإيجار</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                مصدر العقار
              </label>
              <select
                value={form.is_agency_property ? "true" : "false"}
                onChange={(e) => update("is_agency_property", e.target.value === "true")}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              >
                <option value="true">عقار الوكالة</option>
                <option value="false">عقار عميل</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                نوع العقار
              </label>
              <select
                value={form.property_type}
                onChange={(e) => {
                  update("property_type", e.target.value);
                  update("property_category", e.target.value);
                }}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              >
                {PROPERTY_TYPE_CHOICES.map((choice) => (
                  <option key={choice} value={choice}>
                    {choice}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                المنطقة
              </label>
              <input
                type="text"
                value={form.region}
                onChange={(e) => update("region", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                المدينة
              </label>
              <input
                type="text"
                value={form.city}
                onChange={(e) => update("city", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                الحي
              </label>
              <input
                type="text"
                value={form.district}
                onChange={(e) => update("district", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                السعر
              </label>
              <input
                type="text"
                required
                value={form.price_display}
                onChange={(e) => update("price_display", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                المساحة (م²)
              </label>
              <input
                type="number"
                min={0}
                value={form.area}
                onChange={(e) => update("area", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                الغرف
              </label>
              <input
                type="number"
                min={0}
                value={form.rooms}
                onChange={(e) => update("rooms", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                دورات المياه
              </label>
              <input
                type="number"
                min={0}
                value={form.bathrooms}
                onChange={(e) => update("bathrooms", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              العمر
            </label>
            <input
              type="text"
              value={form.age}
              onChange={(e) => update("age", e.target.value)}
              className="w-full md:w-1/4 border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              الوصف
            </label>
            <textarea
              rows={4}
              value={form.description}
              onChange={(e) => update("description", e.target.value)}
              className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              صور العقار
            </label>
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              onChange={(e) => setImages(Array.from(e.target.files || []))}
              className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
            {images.length > 0 && (
              <p className="text-xs text-slate-500 font-medium mt-1">
                تم اختيار {images.length} صورة
              </p>
            )}
            <p className="text-xs text-slate-500 font-normal mt-1">
              حتى 20 صورة، وبحد أقصى 10 ميجا للصورة (JPG أو PNG أو WEBP)
            </p>
          </div>

          {error && (
            <p className="text-red-600 font-medium text-sm break-words">{error}</p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="bg-navy text-white font-bold rounded-lg py-3 hover:bg-slate-800 transition disabled:opacity-50 mt-2"
          >
            {loading ? "جارِ الحفظ..." : "حفظ العقار"}
          </button>
        </form>
      </div>
    </div>
  );
}
