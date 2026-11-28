"use client";

interface Props {
  id: string;
  accept: string;
  /** The button's words, e.g. "اختيار الصور". */
  buttonLabel: string;
  /** What is chosen so far, beside the button. */
  note: string;
  disabled?: boolean;
  onPick: (files: File[]) => void;
}

/** "Choose files" in the page's own language: the browser's own button and its "No file chosen"
 * come in the browser's language, so the real input is kept for screen readers and the keyboard
 * and this button stands in for it. */
export default function EmployeeFilePicker({ id, accept, buttonLabel, note, disabled = false, onPick }: Props) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <input
        id={id}
        type="file"
        accept={accept}
        multiple
        disabled={disabled}
        onChange={(event) => {
          onPick(Array.from(event.target.files ?? []));
          // So choosing the same files again after removing them still counts as a change.
          event.target.value = "";
        }}
        className="peer sr-only"
      />
      <label
        htmlFor={id}
        className="btn btn-outline btn-sm cursor-pointer peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-gold peer-disabled:cursor-not-allowed peer-disabled:opacity-50"
      >
        {buttonLabel}
      </label>
      <span className="text-sm text-slate-500">{note}</span>
    </div>
  );
}
