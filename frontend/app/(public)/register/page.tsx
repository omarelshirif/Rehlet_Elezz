"use client";

import { use, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import FieldProblem from "@/components/FieldProblem";
import { ApiError } from "@/lib/api";
import { fieldProblems, safeNext, sendProblem } from "../_lib/forms";

// Django says in Arabic what it refuses in a field, and that is what the form shows beside
// it. Should a refusal come in another language, the field is still known: this says what to
// fix in it.
const FIELD_PROBLEMS: Record<string, string> = {
  username: "اسم المستخدم مستعمل من قبل أو غير صالح. اختر اسمًا آخر من حروف وأرقام بلا مسافات.",
  email: "البريد الإلكتروني غير صالح أو مسجَّل من قبل.",
  password: "كلمة المرور غير مقبولة. اختر 8 أحرف على الأقل، وليست أرقامًا فقط.",
};
const FIELDS = Object.keys(FIELD_PROBLEMS);

export default function RegisterPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string | string[] }>;
}) {
  // Set when something that needs an account sent the visitor here: they go back to it after.
  const next = safeNext(use(searchParams).next);
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  // Why a field was refused, by the field's name: shown beside the field.
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setProblems({});
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, email, password }),
      });
      const data: unknown = await res.json();
      if (!res.ok) {
        setProblems(fieldProblems(data, FIELD_PROBLEMS));
        setError(sendProblem(new ApiError(res.status, "", data), FIELDS));
        setLoading(false);
        return;
      }
      router.push(next ?? "/");
      router.refresh();
    } catch (err) {
      setError(sendProblem(err));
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
              aria-invalid={Boolean(problems.username) || undefined}
              aria-describedby={problems.username ? "register-username-problem" : "register-username-hint"}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="field w-full"
            />
            <p id="register-username-hint" className="text-xs text-slate-500 font-normal mt-1">
              حروف وأرقام بلا مسافات
            </p>
            <FieldProblem id="register-username-problem" message={problems.username} />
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
              aria-invalid={Boolean(problems.email) || undefined}
              aria-describedby={problems.email ? "register-email-problem" : undefined}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="field w-full"
            />
            <FieldProblem id="register-email-problem" message={problems.email} />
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
              aria-invalid={Boolean(problems.password) || undefined}
              aria-describedby={problems.password ? "register-password-problem" : "register-password-hint"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="field w-full"
            />
            <p id="register-password-hint" className="text-xs text-slate-500 font-normal mt-1">
              8 أحرف على الأقل
            </p>
            <FieldProblem id="register-password-problem" message={problems.password} />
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
            {loading ? "جارِ الإنشاء..." : "إنشاء الحساب"}
          </button>
        </form>

        <p className="text-center text-sm text-slate-500 font-normal mt-6">
          لديك حساب بالفعل؟{" "}
          <Link
            href={next ? `/login?next=${encodeURIComponent(next)}` : "/login"}
            className="text-navy font-medium underline"
          >
            تسجيل الدخول
          </Link>
        </p>
      </div>
    </div>
  );
}
