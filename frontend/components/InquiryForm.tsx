"use client";

import { useState } from "react";
import { API_BASE_URL } from "@/lib/api";

// --- Design decision (documented per task spec) -----------------------------
// Django's POST /api/inquiries/ requires {customer, property, message} where
// `customer` is a foreign key to an *existing* Customer row. The old Django
// template flow assumed a Customer already existed (created via the staff
// dashboard); there is no public endpoint to create a Customer from an
// anonymous visitor's name/phone, and PropertyRequest (which does take
// customer_name/customer_phone strings) is a different model that represents
// a search request, not a per-property inquiry.
//
// Rather than silently inventing backend behavior that doesn't exist, this
// form collects name/phone/message and attempts POST /api/inquiries/ with
// {property, message} (folding name+phone into the message text, omitting
// `customer`). If the backend rejects it (expected, since `customer` is
// required), we catch that and fall back to showing the property's direct
// phone/WhatsApp contact so the page is never blocked on this gap. Wiring a
// real "anonymous inquiry auto-creates Customer" flow needs a backend change
// (e.g. making `customer` optional or accepting name/phone on the endpoint)
// — flagged in the final report, not implemented here.
export default function InquiryForm({ propertyId }: { propertyId: number }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "sent" | "fallback">(
    "idle"
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatus("sending");
    try {
      const res = await fetch(`${API_BASE_URL}/inquiries/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          property: propertyId,
          message: `${name} (${phone}): ${message}`,
        }),
      });
      if (res.ok) {
        setStatus("sent");
      } else {
        setStatus("fallback");
      }
    } catch {
      setStatus("fallback");
    }
  };

  if (status === "sent") {
    return (
      <div className="bg-green-50 border border-green-200 text-green-700 rounded-xl p-4 font-bold text-center">
        تم إرسال استفسارك بنجاح، سيتواصل معك فريقنا قريباً.
      </div>
    );
  }

  if (status === "fallback") {
    return (
      <div className="bg-amber-50 border border-amber-200 text-amber-800 rounded-xl p-4 font-bold text-center">
        لم نتمكن من إرسال النموذج تلقائياً حالياً، يرجى التواصل معنا مباشرة عبر
        بيانات الاتصال أعلاه وسنسعد بمساعدتك.
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3">
      <input
        type="text"
        required
        placeholder="الاسم"
        value={name}
        onChange={(e) => setName(e.target.value)}
        className="border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
      />
      <input
        type="tel"
        required
        placeholder="رقم الجوال"
        value={phone}
        onChange={(e) => setPhone(e.target.value)}
        className="border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
      />
      <textarea
        required
        placeholder="رسالتك / استفسارك"
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        rows={3}
        className="border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
      />
      <button
        type="submit"
        disabled={status === "sending"}
        className="bg-navy text-white font-black rounded-xl py-2.5 hover:bg-slate-800 transition disabled:opacity-50"
      >
        {status === "sending" ? "جارِ الإرسال..." : "إرسال الاستفسار"}
      </button>
    </form>
  );
}
