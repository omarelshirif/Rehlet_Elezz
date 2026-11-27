"use client";

import { use, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

export default function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ password_changed?: string }>;
}) {
  const { password_changed: passwordChanged } = use(searchParams);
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
        setError(data.detail || "اسم المستخدم أو كلمة المرور غير صحيحة");
        setLoading(false);
        return;
      }
      if (data.is_staff) {
        router.push("/employee");
      } else {
        router.push("/");
      }
      router.refresh();
    } catch {
      setError("حدث خطأ غير متوقع، حاول مرة أخرى.");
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
          <p className="bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-lg p-3 font-medium text-sm text-center mb-4">
            تم تغيير كلمة المرور. سجّل الدخول بكلمة المرور الجديدة.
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

          {error && <p className="text-red-600 font-medium text-sm">{error}</p>}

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
          <Link href="/register" className="text-navy font-medium underline">
            إنشاء حساب جديد
          </Link>
        </p>
      </div>
    </div>
  );
}
