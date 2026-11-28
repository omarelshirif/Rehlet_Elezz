"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchAccount, type Account } from "@/lib/account";
import { fieldProblems, sendProblem } from "@/app/(public)/_lib/forms";
import FieldProblem from "@/components/FieldProblem";
import { API_BASE_URL, ApiError } from "@/lib/api";

type FormStatus = "idle" | "sending" | "sent" | "error";

const LABEL = "block text-sm font-medium text-slate-600 mb-1";
// The fields a refusal is shown beside; a refusal of anything else is said above the button.
const FIELDS_WITH_A_PLACE = ["customer_name", "customer_phone", "message"] as const;

export default function InquiryForm({ propertyId }: { propertyId: number }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<FormStatus>("idle");
  const [error, setError] = useState("");
  // Django's refusal of a field, by the field's name: shown beside the field.
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [account, setAccount] = useState<Account | null>(null);

  useEffect(() => {
    let active = true;
    fetchAccount().then((found) => {
      if (!active || !found) return;
      setAccount(found);
      setName((prev) => prev || found.name);
      setPhone((prev) => prev || found.phone);
    });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatus("sending");
    setError("");
    setProblems({});
    try {
      const res = await fetch(account ? "/api/account/inquiries" : `${API_BASE_URL}/inquiries/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          property: propertyId,
          message,
          customer_name: name,
          customer_phone: phone,
        }),
      });
      if (res.ok) {
        setStatus("sent");
        return;
      }
      const data: unknown = await res.json().catch(() => null);
      setProblems(fieldProblems(data));
      setError(sendProblem(new ApiError(res.status, "", data), FIELDS_WITH_A_PLACE));
    } catch (err) {
      setError(sendProblem(err));
    }
    setStatus("error");
  };

  if (status === "sent") {
    return (
      <div role="status" className="bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-lg p-4 font-medium text-center">
        تم إرسال استفسارك بنجاح، سيتواصل معك فريقنا قريباً.
        {account && (
          <Link href="/account/inquiries" className="block mt-2 underline">
            متابعة استفساراتي
          </Link>
        )}
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3">
      <div>
        <label htmlFor="inquiry-name" className={LABEL}>
          الاسم
        </label>
        <input
          id="inquiry-name"
          type="text"
          required
          maxLength={100}
          autoComplete="name"
          aria-invalid={Boolean(problems.customer_name) || undefined}
          aria-describedby={problems.customer_name ? "inquiry-name-problem" : undefined}
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="field w-full"
        />
        <FieldProblem id="inquiry-name-problem" message={problems.customer_name} />
      </div>
      <div>
        <label htmlFor="inquiry-phone" className={LABEL}>
          رقم الجوال
        </label>
        <input
          id="inquiry-phone"
          type="tel"
          required
          maxLength={30}
          autoComplete="tel"
          inputMode="tel"
          // A number reads left to right, and its "+" belongs at its start.
          dir="ltr"
          placeholder="05XXXXXXXX"
          aria-invalid={Boolean(problems.customer_phone) || undefined}
          aria-describedby={problems.customer_phone ? "inquiry-phone-problem" : undefined}
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          className="field w-full text-end"
        />
        <FieldProblem id="inquiry-phone-problem" message={problems.customer_phone} />
      </div>
      <div>
        <label htmlFor="inquiry-message" className={LABEL}>
          رسالتك أو استفسارك
        </label>
        <textarea
          id="inquiry-message"
          required
          maxLength={2000}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          rows={3}
          aria-invalid={Boolean(problems.message) || undefined}
          aria-describedby={problems.message ? "inquiry-message-problem" : undefined}
          className="field w-full"
        />
        <FieldProblem id="inquiry-message-problem" message={problems.message} />
      </div>
      {status === "error" && (
        <p role="alert" className="text-danger text-sm font-medium">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={status === "sending"}
        className="btn btn-primary"
      >
        {status === "sending" ? "جارِ الإرسال..." : "إرسال الاستفسار"}
      </button>
    </form>
  );
}
