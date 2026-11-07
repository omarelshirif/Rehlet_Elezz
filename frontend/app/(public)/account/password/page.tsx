"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, firstFieldError } from "@/lib/api";
import { postAsAccount } from "@/lib/account";

const FIELD_CLASS =
  "w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold";

export default function ChangePasswordPage() {
  const router = useRouter();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await postAsAccount("/api/account/password", {
        current_password: current,
        new_password: next,
      });
      await fetch("/api/auth/logout", { method: "POST" });
      // The account pages need a session, so the confirmation shows on the login page.
      router.push("/login?password_changed=1");
      router.refresh();
      return;
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 429
          ? "محاولات كثيرة، يرجى المحاولة لاحقًا."
          : (err instanceof ApiError && firstFieldError(err.data)) || "تعذر تغيير كلمة المرور."
      );
    }
    setSaving(false);
  };

  return (
    <form onSubmit={handleSubmit} className="max-w-md bg-white rounded-xl shadow-sm border border-line p-6 flex flex-col gap-4">
      <div>
        <label htmlFor="current-password" className="block text-sm font-medium text-slate-600 mb-1">
          كلمة المرور الحالية
        </label>
        <input
          id="current-password"
          type="password"
          required
          autoComplete="current-password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          className={FIELD_CLASS}
        />
      </div>
      <div>
        <label htmlFor="new-password" className="block text-sm font-medium text-slate-600 mb-1">
          كلمة المرور الجديدة
        </label>
        <input
          id="new-password"
          type="password"
          required
          autoComplete="new-password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
          className={FIELD_CLASS}
        />
        <p className="text-xs text-slate-400 font-normal mt-1">8 أحرف على الأقل</p>
      </div>
      {error && <p className="text-sm font-medium text-red-600">{error}</p>}
      <button
        type="submit"
        disabled={saving}
        className="px-6 py-2.5 rounded-lg font-bold bg-navy text-white hover:bg-slate-800 transition disabled:opacity-60"
      >
        تغيير كلمة المرور
      </button>
    </form>
  );
}
