"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export default function FavoriteButton({
  propertyId,
  saved: initiallySaved,
  loggedIn,
}: {
  propertyId: number;
  saved: boolean;
  loggedIn: boolean;
}) {
  const router = useRouter();
  const [saved, setSaved] = useState(initiallySaved);
  const [busy, setBusy] = useState(false);

  const toggle = async () => {
    if (!loggedIn) {
      router.push("/login");
      return;
    }
    const next = !saved;
    setBusy(true);
    setSaved(next);
    try {
      const res = await fetch(
        next ? "/api/account/favorites" : `/api/account/favorites/${propertyId}`,
        next
          ? {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ property: propertyId }),
            }
          : { method: "DELETE" }
      );
      if (res.ok) router.refresh();
      else setSaved(!next);
    } catch {
      setSaved(!next);
    }
    setBusy(false);
  };

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={busy}
      aria-pressed={saved}
      aria-label={saved ? "إزالة من المفضلة" : "إضافة إلى المفضلة"}
      title={saved ? "إزالة من المفضلة" : "إضافة إلى المفضلة"}
      className="w-10 h-10 rounded-full bg-white shadow-sm border border-line flex items-center justify-center hover:scale-110 transition disabled:opacity-60"
    >
      <svg
        viewBox="0 0 24 24"
        className="w-5 h-5"
        fill={saved ? "var(--color-gold)" : "none"}
        stroke={saved ? "var(--color-gold)" : "var(--color-navy)"}
        strokeWidth="2"
        aria-hidden="true"
      >
        <path d="M12 21s-7.5-4.6-10-9.3C.3 8.2 2.2 4 6.2 4c2.4 0 4.3 1.3 5.8 3.5C13.5 5.3 15.4 4 17.8 4c4 0 5.9 4.2 4.2 7.7C19.5 16.4 12 21 12 21z" />
      </svg>
    </button>
  );
}
