// Sending one match from the platform's own WhatsApp window, as the staff's send buttons do
// it (Django: EmployeeMatchSendWhatsappAPIView), and marking a match sent by hand.
import type { MediaItem } from "@/components/MediaSelection";

/** How a send ended. Only "failed" means nothing went out. */
export type SendResult =
  | { state: "sent"; files: number }
  /** The text reached the customer and the photos did not: the match counts as sent. */
  | { state: "partial"; detail: string }
  /** The window was still at it when the wait ran out; the match is marked when it ends. */
  | { state: "pending"; detail: string }
  /** Refused: this listing already went to this customer. Sent again only on asking. */
  | { state: "already-sent"; sentAt: string | null; sentByName: string | null }
  | { state: "failed"; error: string };

export interface SendOptions {
  /** The employee was told it went before and wants it sent again. */
  again?: boolean;
  /** Only the files, after a send whose text arrived without them. */
  photosOnly?: boolean;
}

interface Answer {
  files?: number;
  detail?: string;
  code?: string;
  partial?: boolean;
  pending?: boolean;
  sent_at?: string | null;
  sent_by_name?: string | null;
}

const PARTIAL_NOTE = "وصل نص الرسالة إلى العميل ولم تصل الصور.";
const PENDING_NOTE =
  "الإرسال ما زال جاريًا في نافذة واتساب المنصة، وسيُعلَّم «تم الإرسال» تلقائيًا عند اكتماله. لا تضغط الإرسال مرة أخرى الآن.";

const SENT_TIME = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
  day: "numeric",
  month: "long",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Riyadh",
});

/** "سبق إرسال هذا العقار إلى هذا العميل يوم 28 نوفمبر في 2:05 م بواسطة نورة." Sends from before
 * the time and the sender were kept have neither. */
export function alreadySentText(result: { sentAt: string | null; sentByName: string | null }): string {
  const when = result.sentAt ? ` يوم ${SENT_TIME.format(new Date(result.sentAt))}` : "";
  const who = result.sentByName ? ` بواسطة ${result.sentByName}` : "";
  return `سبق إرسال هذا العقار إلى هذا العميل${when}${who}.`;
}

/** Says a match's message went out. False when it couldn't be saved. */
export async function markMatchSent(matchId: number): Promise<boolean> {
  try {
    const res = await fetch(`/api/employee/matches/${matchId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_sent_to_customer: true }),
      keepalive: true,
    });
    return res.ok;
  } catch {
    return false;
  }
}

/** Sends one match's listing, then these files. The server marks the match sent once the
 * text has gone, and refuses a listing the customer already got unless `again` is set. */
export async function sendMatchNow(matchId: number, media: MediaItem[], options: SendOptions = {}): Promise<SendResult> {
  try {
    const res = await fetch(`/api/employee/matches/${matchId}/send-whatsapp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_ids: media.filter((item) => item.kind === "image").map((item) => item.id),
        video_ids: media.filter((item) => item.kind === "video").map((item) => item.id),
        // The press on "photos only" is itself the go-ahead to send to this customer again.
        ...(options.again || options.photosOnly ? { again: true } : {}),
        ...(options.photosOnly ? { photos_only: true } : {}),
      }),
    });
    const data: Answer = await res.json().catch(() => ({}));
    if (res.status === 409 && data.code === "already_sent") {
      return { state: "already-sent", sentAt: data.sent_at ?? null, sentByName: data.sent_by_name ?? null };
    }
    if (!res.ok) return { state: "failed", error: data.detail || "تعذر الإرسال." };
    if (data.pending) return { state: "pending", detail: data.detail || PENDING_NOTE };
    if (data.partial) return { state: "partial", detail: data.detail || PARTIAL_NOTE };
    return { state: "sent", files: data.files ?? 0 };
  } catch {
    return { state: "failed", error: "تعذر الوصول للمنصة." };
  }
}
