"use client";

import { useState } from "react";
import { apiPost, ApiError } from "@/lib/api";
import { PROPERTY_TYPE_CHOICES, REQUEST_TYPE_CHOICES } from "@/lib/types";

interface FormState {
  request_type: string;
  property_category: string;
  property_type: string;
  region: string;
  city: string;
  district: string;
  min_price: string;
  max_price: string;
  customer_name: string;
  customer_phone: string;
}

const initialState: FormState = {
  request_type: REQUEST_TYPE_CHOICES[0].value,
  property_category: PROPERTY_TYPE_CHOICES[0],
  property_type: PROPERTY_TYPE_CHOICES[0],
  region: "",
  city: "",
  district: "",
  min_price: "",
  max_price: "",
  customer_name: "",
  customer_phone: "",
};

export default function PropertyRequestPage() {
  const [form, setForm] = useState<FormState>(initialState);
  const [status, setStatus] = useState<"idle" | "sending" | "sent" | "error">(
    "idle"
  );
  const [errorMsg, setErrorMsg] = useState<string>("");

  const update = (field: keyof FormState, value: string) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatus("sending");
    setErrorMsg("");
    try {
      await apiPost("/property-requests/", {
        request_type: form.request_type,
        property_category: form.property_category,
        property_type: form.property_type,
        region: form.region,
        city: form.city,
        district: form.district,
        min_price: form.min_price ? Number(form.min_price) : undefined,
        max_price: form.max_price ? Number(form.max_price) : undefined,
        customer_name: form.customer_name,
        customer_phone: form.customer_phone,
      });
      setStatus("sent");
    } catch (err) {
      setStatus("error");
      if (err instanceof ApiError) {
        setErrorMsg("تحقق من صحة البيانات المدخلة وحاول مرة أخرى.");
      } else {
        setErrorMsg("حدث خطأ غير متوقع، حاول مرة أخرى.");
      }
    }
  };

  if (status === "sent") {
    return (
      <div className="container mx-auto px-4 py-20 text-center">
        <div className="max-w-lg mx-auto bg-green-50 border border-green-200 rounded-2xl p-10">
          <h1 className="text-2xl font-black text-green-700 mb-3">
            تم استلام طلبك بنجاح
          </h1>
          <p className="text-green-700 font-medium">
            سيتواصل معك فريقنا في أقرب وقت لمساعدتك في إيجاد العقار المناسب.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-2xl mx-auto">
        <div className="mb-8 text-center">
          <h1 className="text-3xl font-black text-navy mb-2">
            اطلب عقارك المثالي
          </h1>
          <p className="text-slate-500 font-medium">
            عبّئ النموذج وسيتواصل معك فريقنا لإيجاد أفضل العروض المطابقة
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-2xl shadow-md border border-slate-100 p-6 flex flex-col gap-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                الاسم
              </label>
              <input
                type="text"
                required
                value={form.customer_name}
                onChange={(e) => update("customer_name", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                رقم الجوال
              </label>
              <input
                type="tel"
                required
                value={form.customer_phone}
                onChange={(e) => update("customer_phone", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-bold text-slate-600 mb-1">
              نوع الطلب
            </label>
            <div className="flex gap-3">
              {REQUEST_TYPE_CHOICES.map((choice) => (
                <label
                  key={choice.value}
                  className={`flex-1 text-center border-2 rounded-xl py-2.5 font-bold cursor-pointer transition ${
                    form.request_type === choice.value
                      ? "border-gold bg-amber-50 text-navy"
                      : "border-slate-200 text-slate-500"
                  }`}
                >
                  <input
                    type="radio"
                    name="request_type"
                    value={choice.value}
                    checked={form.request_type === choice.value}
                    onChange={(e) => update("request_type", e.target.value)}
                    className="sr-only"
                  />
                  {choice.label}
                </label>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                تصنيف العقار
              </label>
              <select
                value={form.property_category}
                onChange={(e) => update("property_category", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              >
                {PROPERTY_TYPE_CHOICES.map((choice) => (
                  <option key={choice} value={choice}>
                    {choice}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                نوع العقار
              </label>
              <select
                value={form.property_type}
                onChange={(e) => update("property_type", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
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
              <label className="block text-sm font-bold text-slate-600 mb-1">
                المنطقة
              </label>
              <input
                type="text"
                required
                value={form.region}
                onChange={(e) => update("region", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                المدينة
              </label>
              <input
                type="text"
                required
                value={form.city}
                onChange={(e) => update("city", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                الحي
              </label>
              <input
                type="text"
                required
                value={form.district}
                onChange={(e) => update("district", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                أقل سعر
              </label>
              <input
                type="number"
                min={0}
                value={form.min_price}
                onChange={(e) => update("min_price", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
            <div>
              <label className="block text-sm font-bold text-slate-600 mb-1">
                أعلى سعر
              </label>
              <input
                type="number"
                min={0}
                value={form.max_price}
                onChange={(e) => update("max_price", e.target.value)}
                className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
            </div>
          </div>

          {status === "error" && (
            <p className="text-red-600 font-bold text-sm">{errorMsg}</p>
          )}

          <button
            type="submit"
            disabled={status === "sending"}
            className="bg-[#eab308] text-[#0f172a] font-black rounded-xl py-3 hover:bg-[#d9a706] transition disabled:opacity-50"
          >
            {status === "sending" ? "جارِ الإرسال..." : "إرسال الطلب"}
          </button>
        </form>
      </div>
    </div>
  );
}
