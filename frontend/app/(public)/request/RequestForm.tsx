"use client";

import { useEffect, useState } from "react";
import { fetchAccount, type Account } from "@/lib/account";
import { ApiError, apiPost } from "@/lib/api";
import FieldProblem from "@/components/FieldProblem";
import MultiPicker from "@/components/MultiPicker";
import { REQUEST_TYPE_CHOICES, type RequestFormOptions } from "@/lib/types";
import { fieldProblems, postJson, sendProblem } from "../_lib/forms";
import RequestBudget from "./RequestBudget";
import RequestExtras from "./RequestExtras";
import RequestSent from "./RequestSent";
import {
  FIELDS_WITH_A_PLACE,
  budgetUpsideDown,
  requestNumber,
  requestPayload,
  requestSummary,
  type RequestFormState,
} from "./request-form";

const LABEL = "block text-sm font-medium text-slate-600 mb-1";
const HINT = "text-xs text-slate-500 font-normal mt-1";

export default function RequestForm({ options }: { options: RequestFormOptions }) {
  const [form, setForm] = useState<RequestFormState>(() => ({
    request_type: REQUEST_TYPE_CHOICES[0].value,
    property_type: options.property_types[0] ?? "",
    city: options.cities[0]?.name ?? "",
    district: "",
    min_price: "",
    max_price: "",
    min_area: "",
    max_area: "",
    min_rooms: "",
    min_bathrooms: "",
    customer_note: "",
    customer_name: "",
    customer_phone: "",
  }));
  const [status, setStatus] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [errorMsg, setErrorMsg] = useState("");
  // Django's refusal of a field, by the field's name: shown beside the field.
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [sentNumber, setSentNumber] = useState<number | null>(null);
  const [account, setAccount] = useState<Account | null>(null);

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

  const update = (field: keyof RequestFormState, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
    // A refusal is of what was typed before: once the field changes it no longer applies.
    // Both ends of the area are refused as the one text they are sent as.
    const refusedAs = field === "min_area" || field === "max_area" ? "area" : field;
    setProblems((prev) =>
      refusedAs in prev ? Object.fromEntries(Object.entries(prev).filter(([name]) => name !== refusedAs)) : prev,
    );
  };

  const refuse = (message: string) => {
    setStatus("error");
    setErrorMsg(message);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.district) return refuse("اختر حيًا واحدًا على الأقل.");
    if (budgetUpsideDown(form)) return refuse("أقل ميزانية أكبر من أعلى ميزانية. صحّح أحد الرقمين.");
    setStatus("sending");
    setErrorMsg("");
    setProblems({});
    try {
      const payload = requestPayload(form, options.cities.find((city) => city.name === form.city)?.region);
      // Sent from an account, it shows under "طلباتي" and its matches can be followed there.
      const answer = account
        ? await postJson("/api/account/requests", payload)
        : await apiPost<unknown>("/property-requests/", payload);
      setSentNumber(requestNumber(answer));
      setStatus("sent");
    } catch (err) {
      if (err instanceof ApiError) setProblems(fieldProblems(err.data));
      refuse(sendProblem(err, FIELDS_WITH_A_PLACE));
    }
  };

  if (status === "sent") {
    return (
      <RequestSent
        number={sentNumber}
        summary={requestSummary(form)}
        phone={form.customer_phone}
        fromAccount={account !== null}
      />
    );
  }

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-2xl mx-auto">
        <div className="mb-8 text-center">
          <h1 className="page-title mb-2">
            اطلب عقارك المثالي
          </h1>
          <p className="text-slate-500 font-normal">
            عبّئ النموذج وسيتواصل معك فريقنا لإيجاد أفضل العروض المطابقة
          </p>
          <p className="text-sm text-slate-600 mt-2">
            تقديم الطلب مجاني وبلا أي التزام. نطلب رقم جوالك ليتواصل معك فريقنا عند توفّر عقار يناسبك.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="card p-6 flex flex-col gap-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="request-name" className={LABEL}>
                الاسم
              </label>
              <input
                id="request-name"
                type="text"
                required
                maxLength={100}
                autoComplete="name"
                aria-invalid={Boolean(problems.customer_name) || undefined}
                aria-describedby={problems.customer_name ? "request-name-problem" : undefined}
                value={form.customer_name}
                onChange={(e) => update("customer_name", e.target.value)}
                className="field w-full"
              />
              <FieldProblem id="request-name-problem" message={problems.customer_name} />
            </div>
            <div>
              <label htmlFor="request-phone" className={LABEL}>
                رقم الجوال
              </label>
              <input
                id="request-phone"
                type="tel"
                required
                maxLength={30}
                autoComplete="tel"
                inputMode="tel"
                // A number reads left to right, and its "+" belongs at its start.
                dir="ltr"
                aria-invalid={Boolean(problems.customer_phone) || undefined}
                aria-describedby={problems.customer_phone ? "request-phone-problem" : "request-phone-hint"}
                value={form.customer_phone}
                onChange={(e) => update("customer_phone", e.target.value)}
                className="field w-full text-end"
              />
              <p id="request-phone-hint" className={HINT}>
                مثال: <bdi dir="ltr">0501234567</bdi>
              </p>
              <FieldProblem id="request-phone-problem" message={problems.customer_phone} />
            </div>
          </div>

          <fieldset>
            <legend className={LABEL}>نوع الطلب</legend>
            <div className="flex gap-3">
              {REQUEST_TYPE_CHOICES.map((choice) => (
                <label
                  key={choice.value}
                  className={`flex-1 text-center border-2 rounded-lg py-2.5 font-medium cursor-pointer transition has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-navy ${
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
          </fieldset>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="request-property-type" className={LABEL}>
                نوع العقار
              </label>
              <select
                id="request-property-type"
                value={form.property_type}
                onChange={(e) => update("property_type", e.target.value)}
                className="field w-full"
              >
                {/* Seventy types in one run are hard to scan: under their broad kinds when the
                    service sends those, in one list when it doesn't. */}
                {options.type_categories?.length
                  ? options.type_categories.map((kind) => (
                      <optgroup key={kind.value} label={kind.value}>
                        {kind.types.map((choice) => (
                          <option key={choice} value={choice}>
                            {choice}
                          </option>
                        ))}
                      </optgroup>
                    ))
                  : options.property_types.map((choice) => (
                      <option key={choice} value={choice}>
                        {choice}
                      </option>
                    ))}
              </select>
            </div>
            <div>
              <label htmlFor="request-city" className={LABEL}>
                المدينة
              </label>
              <select
                id="request-city"
                required
                value={form.city}
                // Districts belong to their city, so the chosen ones start over.
                onChange={(e) => setForm((prev) => ({ ...prev, city: e.target.value, district: "" }))}
                className="field w-full"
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
            <label htmlFor="district" className={LABEL}>
              الأحياء (يمكن اختيار أكثر من حي)
            </label>
            <MultiPicker
              id="district"
              value={form.district}
              options={options.districts[form.city] ?? []}
              onChange={(value) => update("district", value)}
            />
            <FieldProblem id="district-problem" message={problems.district} />
          </div>

          <RequestBudget form={form} problems={problems} onChange={update} />

          <RequestExtras form={form} problems={problems} onChange={update} />

          {status === "error" && (
            <p role="alert" className="text-danger font-medium text-sm">
              {errorMsg}
            </p>
          )}

          <button
            type="submit"
            disabled={status === "sending"}
            className="btn btn-accent btn-lg"
          >
            {status === "sending" ? "جارِ الإرسال..." : "إرسال الطلب"}
          </button>
        </form>
      </div>
    </div>
  );
}
