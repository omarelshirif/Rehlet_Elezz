"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchAccount, postAsAccount, type Account } from "@/lib/account";
import { apiGet, apiPost, ApiError, firstFieldError } from "@/lib/api";
import MultiPicker from "@/components/MultiPicker";
import { PROPERTY_TYPE_CHOICES, REQUEST_TYPE_CHOICES, type RequestFormOptions } from "@/lib/types";

// Until our own lists arrive, and if they can't be read.
const FALLBACK_OPTIONS: RequestFormOptions = {
  property_types: [...PROPERTY_TYPE_CHOICES],
  cities: [{ name: "الرياض", region: "منطقة الرياض" }],
  regions: ["منطقة الرياض"],
  districts: {},
};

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
  region: "منطقة الرياض",
  city: "الرياض",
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
  const [account, setAccount] = useState<Account | null>(null);
  const [options, setOptions] = useState<RequestFormOptions>(FALLBACK_OPTIONS);

  useEffect(() => {
    let active = true;
    apiGet<RequestFormOptions>("/property-requests/options/")
      .then((data) => {
        const first = data.property_types[0];
        if (!active || !first) return;
        setOptions(data);
        setForm((prev) => ({ ...prev, property_type: first, property_category: first }));
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    fetchAccount().then((found) => {
      if (!active || !found) return;
      setAccount(found);
      setForm((prev) => ({
        ...prev,
        customer_name: prev.customer_name || found.name,
        customer_phone: prev.customer_phone || found.phone,
      }));
    });
    return () => {
      active = false;
    };
  }, []);

  const update = (field: keyof FormState, value: string) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.district) {
      setStatus("error");
      setErrorMsg("اختر حيًا واحدًا على الأقل.");
      return;
    }
    setStatus("sending");
    setErrorMsg("");
    try {
      const payload = {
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
      };
      // Sent from an account, it shows under "طلباتي" and its matches can be followed there.
      if (account) await postAsAccount("/api/account/requests", payload);
      else await apiPost("/property-requests/", payload);
      setStatus("sent");
    } catch (err) {
      setStatus("error");
      if (err instanceof ApiError && err.status === 429) {
        setErrorMsg("تم إرسال عدد كبير من الطلبات، يرجى المحاولة لاحقاً.");
      } else if (err instanceof ApiError && firstFieldError(err.data)) {
        setErrorMsg(firstFieldError(err.data) as string);
      } else if (err instanceof ApiError) {
        setErrorMsg("تحقق من صحة البيانات المدخلة وحاول مرة أخرى.");
      } else {
        setErrorMsg("حدث خطأ غير متوقع، حاول مرة أخرى.");
      }
    }
  };

  if (status === "sent") {
    return (
      <div className="container mx-auto px-4 py-20 text-center">
        <div className="max-w-lg mx-auto bg-green-50 border border-green-200 rounded-xl p-10">
          <h1 className="text-2xl font-bold text-green-700 mb-3">
            تم استلام طلبك بنجاح
          </h1>
          <p className="text-green-700 font-normal">
            سيتواصل معك فريقنا في أقرب وقت لمساعدتك في إيجاد العقار المناسب.
          </p>
          {account && (
            <Link
              href="/account/requests"
              className="inline-block mt-4 px-6 py-2.5 rounded-lg font-bold bg-navy text-white"
            >
              متابعة طلباتي
            </Link>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-2xl mx-auto">
        <div className="mb-8 text-center">
          <h1 className="text-2xl font-bold text-navy mb-2">
            اطلب عقارك المثالي
          </h1>
          <p className="text-slate-500 font-normal">
            عبّئ النموذج وسيتواصل معك فريقنا لإيجاد أفضل العروض المطابقة
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-xl shadow-sm border border-line p-6 flex flex-col gap-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                الاسم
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
              نوع الطلب
            </label>
            <div className="flex gap-3">
              {REQUEST_TYPE_CHOICES.map((choice) => (
                <label
                  key={choice.value}
                  className={`flex-1 text-center border-2 rounded-lg py-2.5 font-medium cursor-pointer transition ${
                    form.request_type === choice.value
                      ? "border-gold bg-amber-50 text-navy"
                      : "border-line text-slate-500"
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
              <label className="block text-sm font-medium text-slate-600 mb-1">
                نوع العقار
              </label>
              <select
                value={form.property_type}
                onChange={(e) => {
                  update("property_type", e.target.value);
                  update("property_category", e.target.value);
                }}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold bg-white"
              >
                {options.property_types.map((choice) => (
                  <option key={choice} value={choice}>
                    {choice}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                المنطقة
              </label>
              <select
                required
                value={form.region}
                onChange={(e) => update("region", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold bg-white"
              >
                {options.regions.map((region) => (
                  <option key={region} value={region}>
                    {region}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                المدينة
              </label>
              <select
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
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold bg-white"
              >
                {options.cities.map((city) => (
                  <option key={city.name} value={city.name}>
                    {city.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label htmlFor="district" className="block text-sm font-medium text-slate-600 mb-1">
              الأحياء (يمكن اختيار أكثر من حي)
            </label>
            <MultiPicker
              id="district"
              value={form.district}
              options={options.districts[form.city] ?? []}
              onChange={(value) => update("district", value)}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-600 mb-1">
                أقل سعر
              </label>
              <input
                type="number"
                min={0}
                value={form.min_price}
                onChange={(e) => update("min_price", e.target.value)}
                className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
              />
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
          </div>

          {status === "error" && (
            <p className="text-red-600 font-medium text-sm">{errorMsg}</p>
          )}

          <button
            type="submit"
            disabled={status === "sending"}
            className="bg-gold text-navy font-bold rounded-lg py-3 hover:brightness-95 transition disabled:opacity-50"
          >
            {status === "sending" ? "جارِ الإرسال..." : "إرسال الطلب"}
          </button>
        </form>
      </div>
    </div>
  );
}
