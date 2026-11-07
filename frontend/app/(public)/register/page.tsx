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
      <div className="max-w-md mx-auto bg-white rounded-xl shadow-sm border border-line p-8">
        <h1 className="text-2xl font-bold text-navy mb-2 text-center">
          إنشاء حساب جديد
        </h1>
        <p className="text-sm text-slate-500 font-normal mb-6 text-center">
          احفظ العقارات التي تعجبك، وتابع طلباتك واستفساراتك والعقارات المناسبة لك.
        </p>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              اسم المستخدم
            </label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              البريد الإلكتروني
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-600 mb-1">
              كلمة المرور
            </label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full border border-line rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
            />
            <p className="text-xs text-slate-400 font-normal mt-1">
              8 أحرف على الأقل
            </p>
          </div>

          {error && <p className="text-red-600 font-medium text-sm">{error}</p>}

          <button
            type="submit"
            disabled={loading}
            className="bg-navy text-white font-bold rounded-lg py-3 hover:bg-slate-800 transition disabled:opacity-50 mt-2"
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
