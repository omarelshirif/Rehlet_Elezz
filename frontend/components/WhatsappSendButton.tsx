"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { copyMedia, useMediaSelection, type MediaItem } from "@/components/MediaSelection";
import {
  alreadySentText,
  markMatchSent,
  sendMatchNow,
  type SendOptions,
  type SendResult,
} from "@/components/EmployeeWhatsappSend";

interface Props {
  matchId: number;
  href: string;
  alreadySent: boolean;
}

const SMALL_BUTTON = "flex-1 rounded-lg py-1.5 text-xs font-bold transition disabled:opacity-50";
const QUIET_BUTTON = "flex-1 rounded-lg border border-line bg-white py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 transition";

const filesText = (count: number) => `${count} ${count === 1 ? "ملف" : "ملفات"}`;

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
  // The text arrived without its photos: the photos alone can still follow it.
  const [photosOwed, setPhotosOwed] = useState(false);
  const [copied, setCopied] = useState<{ count: number; pasting: boolean } | { error: string } | null>(null);

  const chosen = (): MediaItem[] => selection?.items.filter((item) => selection.chosen.has(item.key)) ?? [];

  const send = async (options: SendOptions = {}) => {
    setSending(true);
    setDirect(null);
    const result = await sendMatchNow(matchId, chosen(), options);
    setDirect(result);
    setSending(false);
    if (result.state === "partial") setPhotosOwed(true);
    if (result.state === "sent") setPhotosOwed(false);
    // Either way the text went out, and the page should say the match is sent.
    if (result.state === "sent" || result.state === "partial") router.refresh();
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

  const stillGoing = direct?.state === "pending";

  return (
    <>
      <button
        type="button"
        // A send still under way must not be started a second time.
        disabled={sending || stillGoing}
        onClick={() => void send()}
        className="text-center bg-emerald-600 text-white rounded-lg py-2 font-bold hover:bg-emerald-700 transition disabled:opacity-50"
      >
        {sending ? "جارِ الإرسال..." : alreadySent ? "إرسال مرة أخرى للعميل" : "إرسال للعميل الآن"}
      </button>
      {direct?.state === "sent" && (
        <p role="status" className="text-emerald-700 text-xs font-medium">
          {direct.files ? `تم الإرسال مع ${filesText(direct.files)}.` : "تم الإرسال."}
        </p>
      )}
      {direct?.state === "already-sent" && (
        <div role="alert" className="flex flex-col gap-2 rounded-lg border border-amber-200 bg-amber-50 p-2">
          <p className="text-xs font-medium text-slate-700">
            {alreadySentText(direct)} هل تريد إرساله إلى العميل نفسه مرة أخرى؟
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => void send({ again: true })}
              className={`${SMALL_BUTTON} bg-emerald-600 text-white hover:bg-emerald-700`}
            >
              نعم، أرسله مرة أخرى
            </button>
            <button type="button" onClick={() => setDirect(null)} className={QUIET_BUTTON}>
              إلغاء
            </button>
          </div>
        </div>
      )}
      {photosOwed && !sending && (
        <div role="status" className="flex flex-col gap-2 rounded-lg border border-amber-200 bg-amber-50 p-2">
          <p className="text-xs font-medium text-slate-700">
            وصل نص الرسالة إلى العميل ولم تصل الصور. لا ترسل الرسالة كلها من جديد: أرسل الصور وحدها.
          </p>
          <button
            type="button"
            onClick={() => void send({ photosOnly: true })}
            className={`${SMALL_BUTTON} bg-emerald-600 text-white hover:bg-emerald-700`}
          >
            إرسال الصور فقط
          </button>
        </div>
      )}
      {stillGoing && (
        <div role="status" className="flex flex-col gap-2 rounded-lg border border-line bg-slate-50 p-2">
          <p className="text-xs font-medium text-slate-700">{direct.detail}</p>
          <button
            type="button"
            onClick={() => {
              setDirect(null);
              router.refresh();
            }}
            className={QUIET_BUTTON}
          >
            تحديث الحالة
          </button>
        </div>
      )}
      {direct?.state === "failed" && <p className="text-red-600 text-xs font-medium">{direct.error}</p>}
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
              className={`${SMALL_BUTTON} bg-emerald-600 text-white hover:bg-emerald-700`}
            >
              تم الإرسال
            </button>
            <button type="button" onClick={() => setOpened(false)} className={QUIET_BUTTON}>
              لم أرسل
            </button>
          </div>
        </div>
      )}
      {copied && "count" in copied && (
        <p role="status" className="text-emerald-700 text-xs font-medium">
          {copied.pasting
            ? `تم نسخ ${filesText(copied.count)}، وستُلصق في واتساب تلقائيًا بعد ثوانٍ. ابقَ على شاشة واتساب، وإن لم تُلصق فاضغط Ctrl+V`
            : `تم نسخ ${filesText(copied.count)}. الصقها في المحادثة بـ Ctrl+V`}
        </p>
      )}
      {copied && "error" in copied && <p className="text-red-600 text-xs font-medium">{copied.error}</p>}
      {failed && (
        <p className="text-red-600 text-xs font-medium">تعذر تعليم «تم الإرسال». حاول مرة أخرى أو علّمها يدويًا.</p>
      )}
    </>
  );
}
