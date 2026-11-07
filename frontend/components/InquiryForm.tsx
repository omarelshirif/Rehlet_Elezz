"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchAccount, type Account } from "@/lib/account";
import { API_BASE_URL } from "@/lib/api";

type FormStatus = "idle" | "sending" | "sent" | "error";

// Reads the first message from a DRF error response, e.g. {customer_phone: ["..."]}.
function firstError(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  for (const value of Object.values(data)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}

export default function InquiryForm({ propertyId }: { propertyId: number }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<FormStatus>("idle");
  const [error, setError] = useState("");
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
      setError(
        res.status === 429
          ? "تم إرسال عدد كبير من الاستفسارات، يرجى المحاولة لاحقاً."
          : firstError(await res.json().catch(() => null)) ||
              "تعذر إرسال الاستفسار، يرجى المحاولة مرة أخرى."
      );
    } catch {
      setError("تعذر الاتصال بالخادم، يرجى المحاولة مرة أخرى.");
    }
    setStatus("error");
  };

  if (status === "sent") {
    return (
      <div className="bg-green-50 border border-green-200 text-green-700 rounded-lg p-4 font-medium text-center">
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
      <input
        type="text"
        required
        maxLength={100}
        placeholder="الاسم"
        value={name}
        onChange={(e) => setName(e.target.value)}
        className="border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
      />
      <input
        type="tel"
        required
        maxLength={30}
        placeholder="رقم الجوال"
        value={phone}
        onChange={(e) => setPhone(e.target.value)}
        className="border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
      />
      <textarea
        required
        maxLength={2000}
        placeholder="رسالتك / استفسارك"
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        rows={3}
        className="border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
      />
      {status === "error" && (
        <p role="alert" className="text-red-600 text-sm font-medium">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={status === "sending"}
        className="bg-navy text-white font-bold rounded-lg py-2.5 hover:bg-slate-800 transition disabled:opacity-50"
      >
        {status === "sending" ? "جارِ الإرسال..." : "إرسال الاستفسار"}
      </button>
    </form>
  );
}
