"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import MultiPicker from "@/components/MultiPicker";

export interface EditField {
  name: string;
  label: string;
  /** "multi" chooses several values from a list, saved joined with " - ". */
  type?: "text" | "number" | "textarea" | "select" | "checkbox" | "multi";
  options?: readonly { value: string; label: string }[];
  /** For "multi": the list to choose from, which depends on what another field is set to. */
  choicesBy?: { field: string; choices: Readonly<Record<string, readonly string[]>> };
  /** A select whose empty choice is saved as empty text, for fields the API never stores as null. */
  blankAsText?: boolean;
  /** Spans the whole row on wide screens. */
  wide?: boolean;
}

type Value = string | boolean;

interface Props {
  fields: readonly EditField[];
  initial: Record<string, Value>;
  /** The Route Handler for this record: PATCH saves it, DELETE removes it. */
  endpoint: string;
  /** Where to go after saving or removing. */
  afterSave: string;
  afterDelete: string;
  deleteLabel: string;
  deleteConfirm: string;
}

// DRF reports errors per field, e.g. {phone: ["..."]}.
function firstError(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  for (const value of Object.values(data)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
    if (typeof value === "string") return value;
  }
  return null;
}

const INPUT = "field w-full";

export default function EditForm({
  fields,
  initial,
  endpoint,
  afterSave,
  afterDelete,
  deleteLabel,
  deleteConfirm,
}: Props) {
  const router = useRouter();
  const [values, setValues] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const update = (name: string, value: Value) => setValues((prev) => ({ ...prev, [name]: value }));

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    // Only what was changed is sent: on a synced record every field that is sent stops
    // following its source, so an untouched one must not go along.
    // Numbers and choices the API stores as empty must be sent as null, not "".
    const body = Object.fromEntries(
      fields
        .filter(({ name }) => values[name] !== initial[name])
        .map(({ name, type, blankAsText }) => {
          const value = values[name];
          const isNullable = type === "number" || (type === "select" && !blankAsText);
          return [name, value === "" && isNullable ? null : value];
        })
    );
    if (Object.keys(body).length === 0) {
      router.push(afterSave);
      return;
    }
    try {
      const res = await fetch(endpoint, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        setError(firstError(await res.json().catch(() => null)) || "تعذر الحفظ، تحقق من البيانات.");
        setBusy(false);
        return;
      }
      router.push(afterSave);
      router.refresh();
    } catch {
      setError("تعذر الاتصال بالخادم، حاول مرة أخرى.");
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(deleteConfirm)) return;
    setBusy(true);
    setError("");
    try {
      const res = await fetch(endpoint, { method: "DELETE" });
      if (!res.ok) throw new Error(`status ${res.status}`);
      router.push(afterDelete);
      router.refresh();
    } catch {
      setError("تعذر الحذف، حاول مرة أخرى.");
      setBusy(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="card p-6">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {fields.map((field) => {
          const value = values[field.name];
          if (field.type === "checkbox") {
            return (
              <label key={field.name} className="flex items-center gap-2 font-medium text-slate-700 md:col-span-2">
                <input
                  type="checkbox"
                  checked={Boolean(value)}
                  onChange={(e) => update(field.name, e.target.checked)}
                />
                {field.label}
              </label>
            );
          }
          return (
            <div key={field.name} className={field.wide ? "md:col-span-2" : undefined}>
              <label htmlFor={field.name} className="block text-sm font-medium text-slate-600 mb-1">
                {field.label}
              </label>
              {field.type === "multi" ? (
                <MultiPicker
                  id={field.name}
                  value={String(value ?? "")}
                  options={field.choicesBy?.choices[String(values[field.choicesBy.field] ?? "")] ?? []}
                  onChange={(next) => update(field.name, next)}
                />
              ) : field.type === "textarea" ? (
                <textarea
                  id={field.name}
                  rows={5}
                  value={String(value ?? "")}
                  onChange={(e) => update(field.name, e.target.value)}
                  className={INPUT}
                />
              ) : field.type === "select" ? (
                <select
                  id={field.name}
                  value={String(value ?? "")}
                  onChange={(e) => update(field.name, e.target.value)}
                  className={INPUT}
                >
                  {field.options?.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  id={field.name}
                  type={field.type ?? "text"}
                  value={String(value ?? "")}
                  onChange={(e) => update(field.name, e.target.value)}
                  className={INPUT}
                />
              )}
            </div>
          );
        })}
      </div>

      {error && (
        <p role="alert" className="text-red-600 text-sm font-medium mt-4">
          {error}
        </p>
      )}

      <div className="flex items-center justify-between gap-3 mt-6 flex-wrap">
        <button
          type="submit"
          disabled={busy}
          className="btn btn-primary"
        >
          {busy ? "جارِ الحفظ..." : "حفظ التعديلات"}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={handleDelete}
          className="btn btn-danger"
        >
          {deleteLabel}
        </button>
      </div>
    </form>
  );
}
