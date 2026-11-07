"use client";

import { firstFieldError } from "@/lib/api";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { PROPERTY_TYPE_CHOICES } from "@/lib/types";

interface FormState {
  customer_name: string;
  customer_phone: string;
  purpose: string;
  property_category: string;
  property_type: string;
  region: string;
  city: string;
  district: string;
  max_price: string;
}

const initialState: FormState = {
  customer_name: "",
  customer_phone: "",
  purpose: "بيع",
  property_category: PROPERTY_TYPE_CHOICES[0],
  property_type: PROPERTY_TYPE_CHOICES[0],
  region: "منطقة الرياض",
  city: "الرياض",
  district: "",
  max_price: "",
};

export default function NewEmployeeRequestPage() {
  const router = useRouter();
  const [form, setForm] = useState<FormState>(initialState);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const update = (field: keyof FormState, value: string) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/employee/requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          max_price: form.max_price ? Number(form.max_price) : undefined,
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(firstFieldError(data) || data.detail || "تعذر إضافة الطلب، تحقق من البيانات.");
        setLoading(false);
        return;
      }
      router.push("/employee/requests");
      router.refresh();
    } catch {
      setError("حدث خطأ غير متوقع.");
      setLoading(false);
    }
  };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-2xl mx-auto">
        <h1 className="text-2xl font-bold text-navy mb-6">إضافة طلب جديد</h1>

        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-xl shadow-sm border border-line p-6 flex flex-col gap-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                اسم العميل
              </label>
              <input
                type="text"
                required
                value={form.customer_name}
                onChange={(e) => update("customer_name", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                رقم الجوال
              </label>
              <input
                type="tel"
                required
                value={form.customer_phone}
                onChange={(e) => update("customer_phone", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              الغرض
            </label>
            <div className="flex gap-3">
              {["بيع", "إيجار"].map((p) => (
                <label
                  key={p}
                  className={`flex-1 text-center border-2 rounded-lg py-2.5 font-medium cursor-pointer transition ${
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
                required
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
                required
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
                required
                value={form.district}
                onChange={(e) => update("district", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              أعلى سعر
            </label>
            <input
              type="number"
              min={0}
              value={form.max_price}
              onChange={(e) => update("max_price", e.target.value)}
              className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
          </div>

          {error && <p className="text-red-600 font-medium text-sm">{error}</p>}

          <button
            type="submit"
            disabled={loading}
            className="bg-navy text-white font-bold rounded-lg py-3 hover:bg-slate-800 transition disabled:opacity-50 mt-2"
          >
            {loading ? "جارِ الحفظ..." : "حفظ الطلب"}
          </button>
        </form>
      </div>
    </div>
  );
}
