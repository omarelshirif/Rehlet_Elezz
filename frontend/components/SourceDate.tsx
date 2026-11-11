// Dates as employees read them: day, month name and year, in Riyadh time.
const DATE_FORMAT = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "Asia/Riyadh",
});

const NOT_FROM_SOURCE = "تاريخ المصدر لم يصل بعد، وده يوم إضافته للمنصة";

export function formatDate(value: string): string {
  return DATE_FORMAT.format(new Date(value));
}

/** The source's date, or for older synced rows that don't have it yet, the day it was added. */
export function sourceDateText(date: string | null, addedAt: string): string {
  return date ? formatDate(date) : `أُضيف ${formatDate(addedAt)}`;
}

export default function SourceDate({ date, addedAt }: { date: string | null; addedAt: string }) {
  if (date) return <time dateTime={date}>{formatDate(date)}</time>;
  return (
    <time dateTime={addedAt} title={NOT_FROM_SOURCE} className="text-slate-400">
      أُضيف {formatDate(addedAt)}
    </time>
  );
}

export function SeriousBadge() {
  return (
    <span className="inline-block bg-gold/15 text-gold-deep text-xs font-bold rounded-full px-2 py-0.5 whitespace-nowrap">
      طلب جاد
    </span>
  );
}
