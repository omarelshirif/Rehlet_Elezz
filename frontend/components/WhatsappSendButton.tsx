"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

interface Props {
  matchId: number;
  href: string;
  alreadySent: boolean;
}

/** Opens the chat ready to send in WhatsApp Web; the employee presses send there. */
export default function WhatsappSendButton({ matchId, href, alreadySent }: Props) {
  const router = useRouter();
  const [failed, setFailed] = useState(false);

  const markSent = async () => {
    if (alreadySent) return;
    setFailed(false);
    try {
      const res = await fetch(`/api/employee/matches/${matchId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_sent_to_customer: true }),
        keepalive: true,
      });
      if (!res.ok) throw new Error(`status ${res.status}`);
      router.refresh();
    } catch {
      setFailed(true);
    }
  };

  return (
    <>
      {/* A named window, so every send reuses one WhatsApp Web tab instead of opening another. */}
      <a
        href={href}
        target="rehlet-whatsapp-web"
        onClick={markSent}
        className="text-center bg-green-600 text-white rounded-lg py-2 font-bold hover:bg-green-700 transition"
      >
        {alreadySent ? "إرسال مرة أخرى عبر واتساب" : "إرسال عبر واتساب"}
      </a>
      {failed && (
        <p className="text-red-600 text-xs font-medium">
          فتحنا واتساب، لكن تعذر تعليم «تم الإرسال». علّمها يدويًا.
        </p>
      )}
    </>
  );
}
