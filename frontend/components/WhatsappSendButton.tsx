"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { copyMedia, useMediaSelection, type MediaItem } from "@/components/MediaSelection";

interface Props {
  matchId: number;
  href: string;
  alreadySent: boolean;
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

export type SendResult = { ok: true; files: number } | { ok: false; error: string };

/** Sends one match's listing, then these files, from the platform's own WhatsApp window. The
 * server marks the match sent once the message has gone. */
export async function sendMatchNow(matchId: number, media: MediaItem[]): Promise<SendResult> {
  try {
    const res = await fetch(`/api/employee/matches/${matchId}/send-whatsapp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_ids: media.filter((item) => item.kind === "image").map((item) => item.id),
        video_ids: media.filter((item) => item.kind === "video").map((item) => item.id),
      }),
    });
    const data: { files?: number; detail?: string } = await res.json().catch(() => ({}));
    if (!res.ok) return { ok: false, error: data.detail ?? "تعذر الإرسال." };
    return { ok: true, files: data.files ?? 0 };
  } catch {
    return { ok: false, error: "تعذر الوصول للمنصة." };
  }
}

/** One press sends this listing and its chosen photos to the customer, without leaving the page.
 * Underneath is the old way: open the chat ready in WhatsApp Web, press send there, then say so
 * here, since opening a message isn't sending it. */
export default function WhatsappSendButton({ matchId, href, alreadySent }: Props) {
  const router = useRouter();
  const selection = useMediaSelection();
  const [opened, setOpened] = useState(false);
  const [failed, setFailed] = useState(false);
  const [sending, setSending] = useState(false);
  const [direct, setDirect] = useState<SendResult | null>(null);
  const [copied, setCopied] = useState<{ count: number; pasting: boolean } | { error: string } | null>(null);

  const chosen = (): MediaItem[] => selection?.items.filter((item) => selection.chosen.has(item.key)) ?? [];

  const sendNow = async () => {
    setSending(true);
    setDirect(null);
    const result = await sendMatchNow(matchId, chosen());
    setDirect(result);
    setSending(false);
    if (result.ok) router.refresh();
  };

  const copyChosen = async () => {
    const picked = chosen();
    if (picked.length === 0) return;
    setCopied(null);
    try {
      const result = await copyMedia(picked, true);
      setCopied({ count: result.copied, pasting: result.pasting });
    } catch (err) {
      setCopied({ error: err instanceof Error ? err.message : "تعذر نسخ الصور." });
    }
  };

  const open = () => {
    void copyChosen();
    setFailed(false);
    setOpened(!alreadySent);
  };

  const confirmSent = async () => {
    if (await markMatchSent(matchId)) {
      setOpened(false);
      router.refresh();
    } else {
      setFailed(true);
    }
  };

  return (
    <>
      <button
        type="button"
        disabled={sending}
        onClick={sendNow}
        className="text-center bg-emerald-600 text-white rounded-lg py-2 font-bold hover:bg-emerald-700 transition disabled:opacity-50"
      >
        {sending ? "جاري الإرسال..." : alreadySent ? "إرسال مرة أخرى للعميل" : "إرسال للعميل الآن"}
      </button>
      {direct?.ok && (
        <p role="status" className="text-emerald-700 text-xs font-medium">
          {direct.files ? `تم إرسال الرسالة و${direct.files} ${direct.files === 1 ? "ملف" : "ملفات"}.` : "تم إرسال الرسالة."}
        </p>
      )}
      {direct && !direct.ok && <p className="text-red-600 text-xs font-medium">{direct.error}</p>}
      {/* A named window, so every send reuses one WhatsApp Web tab instead of opening another. */}
      <a
        href={href}
        target="rehlet-whatsapp-web"
        onClick={open}
        className="text-center text-xs font-medium text-slate-500 underline"
      >
        {opened ? "فتح الرسالة مرة أخرى" : "أو افتحها في واتساب ويب وأرسلها بنفسك"}
      </a>
      {opened && (
        <div className="flex flex-col gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-2">
          <p className="text-xs font-medium text-slate-700">اضغط إرسال في واتساب ويب، ثم أكّد هنا.</p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={confirmSent}
              className="flex-1 rounded-lg bg-emerald-600 py-1.5 text-xs font-bold text-white hover:bg-emerald-700 transition"
            >
              تم الإرسال
            </button>
            <button
              type="button"
              onClick={() => setOpened(false)}
              className="flex-1 rounded-lg border border-line bg-white py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 transition"
            >
              لم أرسل
            </button>
          </div>
        </div>
      )}
      {copied && "count" in copied && (
        <p role="status" className="text-emerald-700 text-xs font-medium">
          {copied.pasting
            ? `تم نسخ ${copied.count} ${copied.count === 1 ? "ملف" : "ملفات"}، وهيتلصقوا في واتساب لوحدهم بعد ثواني. خليك على شاشة واتساب، ولو ماتلصقوش اضغط Ctrl+V`
            : `تم نسخ ${copied.count} ${copied.count === 1 ? "ملف" : "ملفات"}. الصقها في المحادثة بـ Ctrl+V`}
        </p>
      )}
      {copied && "error" in copied && <p className="text-red-600 text-xs font-medium">{copied.error}</p>}
      {failed && (
        <p className="text-red-600 text-xs font-medium">تعذر تعليم «تم الإرسال». حاول مرة أخرى أو علّمها يدويًا.</p>
      )}
    </>
  );
}
