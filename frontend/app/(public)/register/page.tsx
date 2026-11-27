"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

export default function RegisterPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, email, password }),
      });
      const data = await res.json();
      if (!res.ok) {
        const firstError =
          typeof data === "object"
            ? (Object.values(data)[0] as string[] | string)
            : null;
        setError(
          (Array.isArray(firstError) ? firstError[0] : firstError) ||
            "تعذر إنشاء الحساب، تحقق من البيانات."
        );
        setLoading(false);
        return;
      }
      router.push(data.is_staff ? "/employee" : "/");
      router.refresh();
    } catch {
      setError("حدث خطأ غير متوقع، حاول مرة أخرى.");
      setLoading(false);
    }
  };

  return (
    <div className="container mx-auto px-4 py-16">
      <div className="card max-w-md mx-auto p-8">
        <h1 className="page-title mb-2 text-center">
          إنشاء حساب جديد
        </h1>
        <p className="text-sm text-slate-500 font-normal mb-6 text-center">
          احفظ العقارات التي تعجبك، وتابع طلباتك واستفساراتك والعقارات المناسبة لك.
        </p>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div>
            <label htmlFor="register-username" className="block text-sm font-medium text-slate-600 mb-1">
              اسم المستخدم
            </label>
            <input
              id="register-username"
              type="text"
              required
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="field w-full"
            />
          </div>
          <div>
            <label htmlFor="register-email" className="block text-sm font-medium text-slate-600 mb-1">
              البريد الإلكتروني
            </label>
            <input
              id="register-email"
              type="email"
              required
              autoComplete="email"
              dir="ltr"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="field w-full"
            />
          </div>
          <div>
            <label htmlFor="register-password" className="block text-sm font-medium text-slate-600 mb-1">
              كلمة المرور
            </label>
            <input
              id="register-password"
              type="password"
              required
              autoComplete="new-password"
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="field w-full"
            />
            <p className="text-xs text-slate-500 font-normal mt-1">
              8 أحرف على الأقل
            </p>
          </div>

          {error && <p className="text-red-600 font-medium text-sm">{error}</p>}

          <button
            type="submit"
            disabled={loading}
            className="btn btn-primary btn-lg mt-2"
          >
            {loading ? "جارِ الإنشاء..." : "إنشاء الحساب"}
          </button>
        </form>

        <p className="text-center text-sm text-slate-500 font-normal mt-6">
          لديك حساب بالفعل؟{" "}
          <Link href="/login" className="text-navy font-medium underline">
            تسجيل الدخول
          </Link>
        </p>
      </div>
    </div>
  );
}
