"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { copyMedia, mediaItems, MAX_MEDIA, type MediaItem } from "@/components/MediaSelection";
import { alreadySentText, markMatchSent, sendMatchNow } from "@/components/EmployeeWhatsappSend";
import type { PropertyImage, PropertyVideo } from "@/lib/types";

export interface QueueItem {
  matchId: number;
  title: string;
  score: number;
  href: string;
  images: PropertyImage[];
  videos?: PropertyVideo[];
}

/** One message to open: what it's about, its link, the matches it covers and the files to paste. */
interface Step {
  title: string;
  href: string;
  matchIds: number[];
  media: MediaItem[];
}

// Enough to choose from without flooding one customer; the employee can tick more.
const SELECTED_AT_FIRST = 5;
// As many as the server puts in one message.
const LISTINGS_PER_MESSAGE = 5;

function chunks<T>(list: T[], size: number): T[][] {
  return Array.from({ length: Math.ceil(list.length / size) }, (_, index) => list.slice(index * size, (index + 1) * size));
}

/** One step per listing, each with the message already written for it. */
function separateSteps(chosen: QueueItem[]): Step[] {
  return chosen.map((item) => ({
    title: item.title,
    href: item.href,
    matchIds: [item.matchId],
    media: mediaItems(item.images, item.videos),
  }));
}

/** The chosen listings of one request, a few to a message, so the customer isn't greeted once per listing. */
async function combinedSteps(requestId: number, chosen: QueueItem[]): Promise<Step[]> {
  const steps: Step[] = [];
  for (const [index, group] of chunks(chosen, LISTINGS_PER_MESSAGE).entries()) {
    const res = await fetch(`/api/employee/requests/${requestId}/whatsapp-message`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ match_ids: group.map((item) => item.matchId), follow_up: index > 0 }),
    });
    const data: { href?: string; detail?: string } = await res.json().catch(() => ({}));
    if (!res.ok || !data.href) throw new Error(data.detail ?? "تعذر تجهيز الرسالة.");
    // WhatsApp takes a limited number of files at once, shared out between the listings.
    const each = Math.floor(MAX_MEDIA / group.length);
    steps.push({
      title: group.length === 1 ? (group[0]?.title ?? "") : `${group.length} عقارات`,
      href: data.href,
      matchIds: group.map((item) => item.matchId),
      media: group.flatMap((item) => mediaItems(item.images, item.videos).slice(0, each)),
    });
  }
  return steps;
}

/**
 * A WhatsApp link fills in one message and the employee presses send, so nothing goes out from
 * here by itself. This walks through the messages one at a time, and a match counts as sent only
 * once the employee says the message went out. With `combineForRequestId` the chosen listings
 * go to that request's customer together, a few to a message.
 */
export default function WhatsappQueue({
  items,
  combineForRequestId,
  heading = "إرسال عدة عقارات لهذا العميل",
  explanation = combineForRequestId === undefined
    ? "كل عقار في رسالة منفصلة بصوره. اختر العقارات، ثم اضغط إرسال على كل عقار ليخرج للعميل."
    : `العقارات المختارة تتجمع في رسالة واحدة (حتى ${LISTINGS_PER_MESSAGE} في الرسالة). تفتح الرسالة جاهزة في واتساب ويب لتضغط إرسال.`,
}: {
  items: QueueItem[];
  combineForRequestId?: number;
  heading?: string;
  explanation?: string;
}) {
  const router = useRouter();
  const [selected, setSelected] = useState(
    () => new Set(items.slice(0, SELECTED_AT_FIRST).map((item) => item.matchId))
  );
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [position, setPosition] = useState(0);
  const [opened, setOpened] = useState(false);
  const [busy, setBusy] = useState(false);
  const [unmarked, setUnmarked] = useState(0);
  const [error, setError] = useState("");
  // A send that neither simply went nor failed: still going, already sent before, or its text
  // arrived without the photos (which can then follow by themselves).
  const [note, setNote] = useState<{ text: string; photosOwed: boolean } | null>(null);

  const toggle = (matchId: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(matchId)) next.delete(matchId);
      else next.add(matchId);
      return next;
    });
  };

  const start = async () => {
    const chosen = items.filter((item) => selected.has(item.matchId));
    setError("");
    if (combineForRequestId === undefined) {
      setSteps(separateSteps(chosen));
      return;
    }
    setBusy(true);
    try {
      setSteps(await combinedSteps(combineForRequestId, chosen));
    } catch (err) {
      setError(err instanceof Error ? err.message : "تعذر تجهيز الرسالة.");
    } finally {
      setBusy(false);
    }
  };

  const advance = () => {
    setOpened(false);
    setNote(null);
    setPosition((current) => current + 1);
  };

  const confirmSent = async (step: Step) => {
    setBusy(true);
    const saved = await Promise.all(step.matchIds.map(markMatchSent));
    setUnmarked((count) => count + saved.filter((ok) => !ok).length);
    setBusy(false);
    advance();
  };

  /** Sends this step's one listing from the platform's own WhatsApp window, then moves on. */
  const sendNow = async (step: Step, photosOnly = false) => {
    const matchId = step.matchIds[0];
    if (matchId === undefined) return;
    setBusy(true);
    setError("");
    const result = await sendMatchNow(matchId, step.media, { photosOnly });
    setBusy(false);
    if (result.state === "sent") advance();
    else if (result.state === "failed") setError(result.error);
    else if (result.state === "already-sent") {
      setNote({ text: `${alreadySentText(result)} انتقل إلى التالي، أو أعد إرساله من بطاقته.`, photosOwed: false });
    } else setNote({ text: result.detail, photosOwed: result.state === "partial" });
  };

  const skip = () => {
    setError("");
    advance();
  };

  const finish = () => {
    setSteps(null);
    setPosition(0);
    setOpened(false);
    setUnmarked(0);
    setError("");
    setNote(null);
    // The page gives this component a new key when the unsent list changes, so it starts over.
    router.refresh();
  };

  if (items.length === 0) return null;

  if (!steps) {
    return (
      <div className="card p-5 mb-6">
        <h3 className="font-bold text-navy mb-1">{heading}</h3>
        <p className="text-sm font-normal text-slate-500 mb-3">{explanation}</p>
        <ul className="max-h-56 overflow-y-auto flex flex-col gap-1 mb-4">
          {items.map((item) => (
            <li key={item.matchId}>
              <label className="flex items-center gap-2 text-sm font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={selected.has(item.matchId)}
                  onChange={() => toggle(item.matchId)}
                />
                <span className="line-clamp-1 flex-1">{item.title}</span>
                <span className="text-xs text-slate-500" dir="ltr">
                  {Math.round(item.score)}%
                </span>
              </label>
            </li>
          ))}
        </ul>
        <button
          type="button"
          disabled={selected.size === 0 || busy}
          onClick={start}
          className="px-5 py-2.5 rounded-lg font-bold bg-emerald-600 text-white hover:bg-emerald-700 transition disabled:opacity-50"
        >
          {busy ? "جاري التجهيز..." : `بدء الإرسال (${selected.size})`}
        </button>
        {error && <p className="text-red-600 text-xs font-medium mt-2">{error}</p>}
      </div>
    );
  }

  const step = steps[position];

  return (
    <div className="bg-white rounded-xl shadow-sm border border-emerald-200 p-5 mb-6 flex flex-col gap-3">
      <h3 className="font-bold text-navy">
        {step ? `الرسالة ${position + 1} من ${steps.length}: ${step.title}` : `انتهت كل الرسائل (${steps.length})`}
      </h3>
      {step && note && (
        <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-medium text-slate-700">
          {note.text}
        </p>
      )}
      {step && step.matchIds.length === 1 && (
        <div className="flex gap-2">
          {/* After a note the whole message is not offered again: its text may be with the customer already. */}
          {(!note || note.photosOwed) && (
            <button
              type="button"
              disabled={busy}
              onClick={() => sendNow(step, Boolean(note))}
              className="flex-1 rounded-lg bg-emerald-600 py-2.5 font-bold text-white hover:bg-emerald-700 transition disabled:opacity-50"
            >
              {busy ? "جارِ الإرسال..." : note ? "إرسال الصور فقط" : "إرسال للعميل الآن"}
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={skip}
            className="rounded-lg border border-line px-4 py-2.5 font-medium text-slate-600 hover:bg-slate-50 transition disabled:opacity-50"
          >
            {note ? "التالي" : "تخطي"}
          </button>
        </div>
      )}
      {step && error && <p className="text-red-600 text-xs font-medium">{error}</p>}
      {step && (
        // A named window, so every message reuses one WhatsApp Web tab.
        <a
          href={step.href}
          target="rehlet-whatsapp-web"
          onClick={() => {
            // The photos go on the clipboard in the same click, to paste in the chat.
            if (step.media.length) copyMedia(step.media, true).catch(() => undefined);
            setOpened(true);
          }}
          className={
            step.matchIds.length === 1 || opened
              ? "text-sm font-medium text-slate-500 underline self-start"
              : "text-center bg-emerald-600 text-white rounded-lg py-2.5 font-bold hover:bg-emerald-700 transition"
          }
        >
          {opened ? "فتح الرسالة مرة أخرى" : step.matchIds.length === 1 ? "أو افتحها في واتساب ويب وأرسلها بنفسك" : "فتح الرسالة في واتساب"}
        </a>
      )}
      {step && opened && (
        <>
          <p className="text-sm font-normal text-slate-500">اضغط إرسال في واتساب ويب، ثم أكّد هنا.</p>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => confirmSent(step)}
              className="flex-1 rounded-lg bg-emerald-600 py-2.5 font-bold text-white hover:bg-emerald-700 transition disabled:opacity-50"
            >
              تم الإرسال
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={advance}
              className="flex-1 rounded-lg border border-line py-2.5 font-medium text-slate-600 hover:bg-slate-50 transition disabled:opacity-50"
            >
              لم أرسل، التالي
            </button>
          </div>
        </>
      )}
      {unmarked > 0 && (
        <p className="text-red-600 text-xs font-medium">
          تعذر تعليم «تم الإرسال» على {unmarked} عقار، علّمها يدويًا.
        </p>
      )}
      <button type="button" onClick={finish} className="text-sm font-medium text-slate-500 underline self-start">
        {step ? "إيقاف الإرسال" : "إنهاء"}
      </button>
    </div>
  );
}
