import type { WhatsappLinkStatus } from "@/lib/api-server";

const LOOKS = {
  linked: { text: "مربوط", dot: "bg-emerald-500", word: "text-emerald-700" },
  unlinked: { text: "يحتاج مسح الرمز", dot: "bg-red-500", word: "text-red-600" },
  unknown: { text: "غير معروف", dot: "bg-slate-300", word: "text-slate-600" },
} as const;

// Said when Django sends no sentence of its own.
const HINTS = {
  linked: "",
  unlinked: "افتح نافذة واتساب المنصة على هذا الجهاز وامسح الرمز بجوال الوكالة، ثم أعد الإرسال.",
  unknown: "يُعرف عند أول إرسال من المنصة بعد تشغيلها.",
} as const;

/** Whether the platform's own WhatsApp window can send right now, said once beside a page's
 * send buttons. It is what the window showed the last time it was used, not a live check. */
export default function EmployeeWhatsappState({ status, className = "" }: { status: WhatsappLinkStatus; className?: string }) {
  const state = status.linked === true ? "linked" : status.linked === false ? "unlinked" : "unknown";
  const look = LOOKS[state];
  const detail = status.detail || HINTS[state];
  return (
    <p className={`flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-600 ${className}`}>
      <span className="flex items-center gap-2" title={detail || undefined}>
        <span className={`h-2 w-2 shrink-0 rounded-full ${look.dot}`} aria-hidden="true" />
        واتساب المنصة: <span className={`font-bold ${look.word}`}>{look.text}</span>
      </span>
      {/* A linked window needs no more words; the other two say what to do or why nobody knows. */}
      {state !== "linked" && detail && <span className="text-xs text-slate-500">{detail}</span>}
    </p>
  );
}
