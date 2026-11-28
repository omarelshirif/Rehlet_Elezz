"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import MultiPicker from "@/components/MultiPicker";
import { PriceHint, SESSION_ENDED_STATUS, SessionEndedNote } from "@/components/EmployeeFormNotes";

export interface EditField {
  name: string;
  label: string;
  /** "multi" chooses several values from a list, saved joined with " - ". "price" is text
   * that should be a number, and says so when it isn't. */
  type?: "text" | "number" | "textarea" | "select" | "checkbox" | "multi" | "price";
  options?: readonly { value: string; label: string }[];
  /** For "multi" and "select": the list to choose from, which depends on what another field
   * is set to. Changing that field empties this one, since its choices are no longer the same. */
  choicesBy?: { field: string; choices: Readonly<Record<string, readonly string[]>> };
  /** A select whose empty choice is saved as empty text, for fields the API never stores as null. */
  blankAsText?: boolean;
  /** Spans the whole row on wide screens. */
  wide?: boolean;
  /** A line under the field saying what it does. */
  hint?: string;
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

interface Problems {
  /** DRF reports errors per field, e.g. {phone: ["..."]}: each is shown under its own field. */
  byField: Record<string, string>;
  /** Whatever isn't about one of the form's fields. */
  general: string;
  sessionEnded?: boolean;
}

const NO_PROBLEMS: Problems = { byField: {}, general: "" };

function firstText(value: unknown): string | null {
  if (typeof value === "string") return value;
  return Array.isArray(value) && typeof value[0] === "string" ? value[0] : null;
}

function problemsIn(data: unknown, fieldNames: readonly string[], fallback: string): Problems {
  const problems: Problems = { byField: {}, general: "" };
  if (typeof data === "object" && data !== null) {
    for (const [key, value] of Object.entries(data)) {
      const text = firstText(value);
      if (!text) continue;
      if (fieldNames.includes(key)) problems.byField[key] = text;
      else if (!problems.general) problems.general = text;
    }
  }
  if (!problems.general && Object.keys(problems.byField).length === 0) problems.general = fallback;
  return problems;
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
  const [problems, setProblems] = useState<Problems>(NO_PROBLEMS);

  const update = (name: string, value: Value) => {
    // A district belongs to its city: the ones chosen for the old city don't carry over.
    const emptied = fields.filter((field) => field.choicesBy?.field === name).map((field) => [field.name, ""]);
    setValues((prev) => ({ ...prev, ...Object.fromEntries(emptied), [name]: value }));
    // What was wrong with this field is being corrected now.
    setProblems((prev) => ({
      ...prev,
      byField: Object.fromEntries(Object.entries(prev.byField).filter(([field]) => field !== name)),
    }));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setProblems(NO_PROBLEMS);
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
        setProblems(
          res.status === SESSION_ENDED_STATUS
            ? { ...NO_PROBLEMS, sessionEnded: true }
            : problemsIn(
                await res.json().catch(() => null),
                fields.map((field) => field.name),
                "تعذر الحفظ، تحقق من البيانات."
              )
        );
        setBusy(false);
        return;
      }
      router.push(afterSave);
      router.refresh();
    } catch {
      setProblems({ ...NO_PROBLEMS, general: "تعذر الاتصال بالخادم، حاول مرة أخرى." });
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(deleteConfirm)) return;
    setBusy(true);
    setProblems(NO_PROBLEMS);
    try {
      const res = await fetch(endpoint, { method: "DELETE" });
      if (res.status === SESSION_ENDED_STATUS) {
        setProblems({ ...NO_PROBLEMS, sessionEnded: true });
        setBusy(false);
        return;
      }
      if (!res.ok) throw new Error(`status ${res.status}`);
      router.push(afterDelete);
      router.refresh();
    } catch {
      setProblems({ ...NO_PROBLEMS, general: "تعذر الحذف، حاول مرة أخرى." });
      setBusy(false);
    }
  };

  /** The menu of a select: its own options, or the other field's list with what is saved now kept in it. */
  const menuOf = (field: EditField, current: string): readonly { value: string; label: string }[] | null => {
    if (!field.choicesBy) return field.options ?? [];
    const { field: source, choices: bySource } = field.choicesBy;
    const choices = bySource[String(values[source] ?? "")] ?? [];
    // Nothing to choose from for this city: the field falls back to free text.
    if (choices.length === 0) return null;
    // A spelling the list doesn't have stays choosable while it is what the record holds.
    const saved = values[source] === initial[source] ? String(initial[field.name] ?? "") : "";
    const listed = [...new Set([saved, current, ...choices])].filter(Boolean);
    return [{ value: "", label: "اختر" }, ...listed.map((choice) => ({ value: choice, label: choice }))];
  };

  return (
    <form onSubmit={handleSave} className="card p-6">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {fields.map((field) => {
          const value = values[field.name];
          const problem = problems.byField[field.name];
          const notes = (
            <>
              {field.type === "price" && <PriceHint value={String(value ?? "")} />}
              {field.hint && <p className="mt-1 text-xs text-slate-500">{field.hint}</p>}
              {problem && (
                <p role="alert" className="mt-1 text-xs font-medium text-red-600">
                  {problem}
                </p>
              )}
            </>
          );
          if (field.type === "checkbox") {
            return (
              <div key={field.name} className="md:col-span-2">
                <label className="flex items-center gap-2 font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={Boolean(value)}
                    onChange={(e) => update(field.name, e.target.checked)}
                  />
                  {field.label}
                </label>
                {notes}
              </div>
            );
          }
          const menu = field.type === "select" ? menuOf(field, String(value ?? "")) : null;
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
              ) : menu ? (
                <select
                  id={field.name}
                  value={String(value ?? "")}
                  onChange={(e) => update(field.name, e.target.value)}
                  className={INPUT}
                >
                  {menu.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  id={field.name}
                  type={field.type === "number" ? "number" : "text"}
                  inputMode={field.type === "price" ? "numeric" : undefined}
                  value={String(value ?? "")}
                  onChange={(e) => update(field.name, e.target.value)}
                  className={INPUT}
                />
              )}
              {notes}
            </div>
          );
        })}
      </div>

      {problems.general && (
        <p role="alert" className="text-red-600 text-sm font-medium mt-4">
          {problems.general}
        </p>
      )}
      {problems.sessionEnded && (
        <div className="mt-4">
          <SessionEndedNote />
        </div>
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
