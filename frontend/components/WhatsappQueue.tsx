"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import PropertyImagesCopy from "@/components/PropertyImagesCopy";
import type { PropertyImage } from "@/lib/types";

export interface QueueItem {
  matchId: number;
  title: string;
  score: number;
  href: string;
  images: PropertyImage[];
}

// Enough to choose from without flooding one customer; the employee can tick more.
const SELECTED_AT_FIRST = 5;

/**
 * A WhatsApp link fills in one message and the employee presses send, so several messages
 * can't go at once from here. This walks through the chosen listings one click at a time.
 */
export default function WhatsappQueue({ items }: { items: QueueItem[] }) {
  const router = useRouter();
  const [selected, setSelected] = useState(
    () => new Set(items.slice(0, SELECTED_AT_FIRST).map((item) => item.matchId))
  );
  const [queue, setQueue] = useState<QueueItem[] | null>(null);
  const [position, setPosition] = useState(0);
  const [unmarked, setUnmarked] = useState(0);

  const toggle = (matchId: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(matchId)) next.delete(matchId);
      else next.add(matchId);
      return next;
    });
  };

  const markSent = async (matchId: number) => {
    try {
      const res = await fetch(`/api/employee/matches/${matchId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_sent_to_customer: true }),
        keepalive: true,
      });
      if (!res.ok) throw new Error(`status ${res.status}`);
    } catch {
      setUnmarked((count) => count + 1);
    }
  };

  const finish = () => {
    setQueue(null);
    setPosition(0);
    setUnmarked(0);
    // The page gives this component a new key when the unsent list changes, so it starts over.
    router.refresh();
  };

  if (items.length === 0) return null;

  if (!queue) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-line p-5 mb-6">
        <h3 className="font-bold text-navy mb-1">إرسال عدة عقارات لهذا العميل</h3>
        <p className="text-sm font-normal text-slate-500 mb-3">
          كل عقار في رسالة منفصلة. اختر العقارات، وستفتح رسالة كل عقار جاهزة في واتساب ويب لتضغط إرسال.
        </p>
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
                <span className="text-xs text-slate-400" dir="ltr">
                  {Math.round(item.score)}%
                </span>
              </label>
            </li>
          ))}
        </ul>
        <button
          type="button"
          disabled={selected.size === 0}
          onClick={() => setQueue(items.filter((item) => selected.has(item.matchId)))}
          className="px-5 py-2.5 rounded-lg font-bold bg-green-600 text-white hover:bg-green-700 transition disabled:opacity-50"
        >
          بدء الإرسال ({selected.size})
        </button>
      </div>
    );
  }

  const next = queue[position];
  const opened = position > 0 ? queue[position - 1] : null;

  return (
    <div className="bg-white rounded-xl shadow-sm border border-green-200 p-5 mb-6 flex flex-col gap-3">
      <h3 className="font-bold text-navy">
        {next ? `الرسالة ${position + 1} من ${queue.length}` : `تم فتح كل الرسائل (${queue.length})`}
      </h3>
      {opened && (
        <p className="text-sm font-normal text-slate-500">
          اضغط إرسال في واتساب ويب لرسالة «{opened.title}»، ثم ارجع هنا.
        </p>
      )}
      {opened && opened.images.length > 0 && <PropertyImagesCopy key={opened.matchId} images={opened.images} />}
      {next && (
        // A named window, so every message reuses one WhatsApp Web tab.
        <a
          href={next.href}
          target="rehlet-whatsapp-web"
          onClick={() => {
            markSent(next.matchId);
            setPosition(position + 1);
          }}
          className="text-center bg-green-600 text-white rounded-lg py-2.5 font-bold hover:bg-green-700 transition"
        >
          فتح رسالة: {next.title}
        </a>
      )}
      {unmarked > 0 && (
        <p className="text-red-600 text-xs font-medium">
          تعذر تعليم «تم الإرسال» على {unmarked} عقار، علّمها يدويًا.
        </p>
      )}
      <button type="button" onClick={finish} className="text-sm font-medium text-slate-500 underline self-start">
        {next ? "إيقاف الإرسال" : "إنهاء"}
      </button>
    </div>
  );
}
