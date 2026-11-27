import Link from "next/link";

interface Props {
  placeholder: string;
  q: string;
  /** Other filters on the page, kept when searching. */
  keep?: Record<string, string | undefined>;
  /** Show the "everything / mine / unassigned" choice, set to the current value. */
  assigned?: string;
}

const ASSIGNED_CHOICES = [
  { value: "", label: "الكل" },
  { value: "me", label: "المسندة لي" },
  { value: "none", label: "غير مسندة" },
];

function hrefWith(params: Record<string, string | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
  }
  const text = query.toString();
  return text ? `?${text}` : "?";
}

export default function ListSearch({ placeholder, q, keep = {}, assigned }: Props) {
  return (
    <div className="flex items-center gap-3 flex-wrap mb-6">
      <form method="get" className="flex gap-2 flex-1 basis-64 min-w-0">
        {Object.entries({ ...keep, assigned }).map(([name, value]) =>
          value ? <input key={name} type="hidden" name={name} value={value} /> : null
        )}
        <input
          type="search"
          name="q"
          defaultValue={q}
          placeholder={placeholder}
          className="field flex-1 min-w-0"
        />
        <button type="submit" className="btn btn-primary shrink-0">
          بحث
        </button>
      </form>
      {assigned !== undefined && (
        <div className="flex gap-2">
          {ASSIGNED_CHOICES.map((choice) => (
            <Link
              key={choice.value}
              href={hrefWith({ ...keep, q, assigned: choice.value })}
              className={`tab ${assigned === choice.value ? "is-on" : ""}`}
            >
              {choice.label}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
