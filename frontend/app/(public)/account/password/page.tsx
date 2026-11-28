"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import FieldProblem from "@/components/FieldProblem";
import { postAsAccount } from "@/lib/account";
import { ApiError } from "@/lib/api";
import { fieldProblems, sendProblem } from "../../_lib/forms";

const FIELD_CLASS = "field w-full";
const LABEL = "block text-sm font-medium text-slate-600 mb-1";
const MIN_LENGTH = 8;
// The fields a refusal is shown beside, as Django names them.
const FIELDS_WITH_A_PLACE = ["current_password", "new_password"] as const;

export default function ChangePasswordPage() {
  const router = useRouter();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState("");
  // Django's refusal of a field, by the field's name: shown beside the field.
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    // Typed blind, a slip in the new password would lock the account's owner out of it.
    if (next !== again) {
      setError("كلمتا المرور الجديدتان غير متطابقتين.");
      return;
    }
    setSaving(true);
    setError("");
    setProblems({});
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
      if (err instanceof ApiError) setProblems(fieldProblems(err.data));
      setError(sendProblem(err, FIELDS_WITH_A_PLACE));
    }
    setSaving(false);
  };

  return (
    <form onSubmit={handleSubmit} className="card max-w-md p-6 flex flex-col gap-4">
      <div>
        <label htmlFor="current-password" className={LABEL}>
          كلمة المرور الحالية
        </label>
        <input
          id="current-password"
          type="password"
          required
          autoComplete="current-password"
          aria-invalid={Boolean(problems.current_password) || undefined}
          aria-describedby={problems.current_password ? "current-password-problem" : undefined}
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          className={FIELD_CLASS}
        />
        <FieldProblem id="current-password-problem" message={problems.current_password} />
      </div>
      <div>
        <label htmlFor="new-password" className={LABEL}>
          كلمة المرور الجديدة
        </label>
        <input
          id="new-password"
          type="password"
          required
          minLength={MIN_LENGTH}
          autoComplete="new-password"
          aria-invalid={Boolean(problems.new_password) || undefined}
          aria-describedby={problems.new_password ? "new-password-problem" : "new-password-hint"}
          value={next}
          onChange={(e) => setNext(e.target.value)}
          className={FIELD_CLASS}
        />
        <p id="new-password-hint" className="text-xs text-slate-500 font-normal mt-1">
          {MIN_LENGTH} أحرف على الأقل
        </p>
        <FieldProblem id="new-password-problem" message={problems.new_password} />
      </div>
      <div>
        <label htmlFor="new-password-again" className={LABEL}>
          تأكيد كلمة المرور الجديدة
        </label>
        <input
          id="new-password-again"
          type="password"
          required
          minLength={MIN_LENGTH}
          autoComplete="new-password"
          value={again}
          onChange={(e) => setAgain(e.target.value)}
          className={FIELD_CLASS}
        />
      </div>
      <p className="text-sm text-slate-600 bg-slate-50 border border-line rounded-lg p-3">
        بعد التغيير سيُسجَّل خروجك من كل الأجهزة، وتدخل من جديد بكلمة المرور الجديدة.
      </p>
      {error && (
        <p role="alert" className="text-sm font-medium text-danger">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={saving}
        className="btn btn-primary"
      >
        {saving ? "جارِ التغيير..." : "تغيير كلمة المرور"}
      </button>
    </form>
  );
}
