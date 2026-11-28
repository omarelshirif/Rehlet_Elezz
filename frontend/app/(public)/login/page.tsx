"use client";

import { use, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { safeNext } from "../_lib/forms";

export default function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ password_changed?: string; next?: string | string[]; for?: string | string[] }>;
}) {
  const { password_changed: passwordChanged, next: nextParam, for: reason } = use(searchParams);
  // Set when something that needs an account sent the visitor here: they go back to it after.
  const next = safeNext(nextParam);
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "تعذر تسجيل الدخول، حاول مرة أخرى.");
        setLoading(false);
        return;
      }
      router.push(next ?? (data.is_staff ? "/employee" : "/"));
      router.refresh();
    } catch {
      setError("تعذّر الاتصال بالخدمة. تحقق من اتصالك ثم حاول مرة أخرى.");
      setLoading(false);
    }
  };

  return (
    <div className="container mx-auto px-4 py-16">
      <div className="card max-w-md mx-auto p-8">
        <h1 className="page-title mb-6 text-center">
          تسجيل الدخول
        </h1>
        {passwordChanged && (
          <p role="status" className="bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-lg p-3 font-medium text-sm text-center mb-4">
            تم تغيير كلمة المرور. سجّل الدخول بكلمة المرور الجديدة.
          </p>
        )}
        {next && (
          <p className="bg-slate-50 border border-line text-slate-700 rounded-lg p-3 text-sm text-center mb-4">
            {reason === "favorite"
              ? "سجّل الدخول لحفظ هذا العقار في مفضلتك، وستعود إليه بعد الدخول."
              : "سجّل الدخول للمتابعة، وستعود إلى الصفحة التي كنت فيها."}
          </p>
        )}
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div>
            <label htmlFor="login-username" className="block text-sm font-medium text-slate-600 mb-1">
              اسم المستخدم
            </label>
            <input
              id="login-username"
              type="text"
              required
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="field w-full"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block text-sm font-medium text-slate-600 mb-1">
              كلمة المرور
            </label>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="field w-full"
            />
          </div>

          {error && (
            <p role="alert" className="text-danger font-medium text-sm">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="btn btn-primary btn-lg mt-2"
          >
            {loading ? "جارِ الدخول..." : "دخول"}
          </button>
        </form>

        <p className="text-center text-sm text-slate-500 font-normal mt-6">
          ليس لديك حساب؟{" "}
          <Link
            href={next ? `/register?next=${encodeURIComponent(next)}` : "/register"}
            className="text-navy font-medium underline"
          >
            إنشاء حساب جديد
          </Link>
        </p>
      </div>
    </div>
  );
}
