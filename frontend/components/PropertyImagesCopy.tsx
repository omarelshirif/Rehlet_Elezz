"use client";

import { useState } from "react";
import Image from "next/image";
import { copyMedia, mediaItems, useMediaSelection } from "@/components/MediaSelection";
import type { PropertyImage, PropertyVideo } from "@/lib/types";

type Status = { kind: "idle" } | { kind: "copying" } | { kind: "copied"; count: number } | { kind: "failed"; message: string };

// A WhatsApp link can only carry text, so photos and videos go to the chat by copy and paste:
// one Ctrl+V in WhatsApp then pastes them all. Inside a MediaSelectionProvider, what's chosen
// here is also what the send buttons beside it copy.
export default function PropertyImagesCopy({ images, videos = [] }: { images: PropertyImage[]; videos?: PropertyVideo[] }) {
  const shared = useMediaSelection();
  const [ownItems] = useState(() => mediaItems(images, videos));
  const [ownChosen, setOwnChosen] = useState<Set<string>>(() => new Set(ownItems.map((item) => item.key)));
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const shown = shared?.items ?? ownItems;
  const chosen = shared?.chosen ?? ownChosen;
  const setChosen = shared?.setChosen ?? setOwnChosen;
  const imageCount = shown.filter((item) => item.kind === "image").length;
  const hasVideos = shown.length > imageCount;

  const toggle = (key: string) => {
    setStatus({ kind: "idle" });
    setChosen((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const allChosen = chosen.size === shown.length;
  const chooseAll = () => {
    setStatus({ kind: "idle" });
    setChosen(() => (allChosen ? new Set() : new Set(shown.map((item) => item.key))));
  };

  const copy = async () => {
    setStatus({ kind: "copying" });
    try {
      // In the order they appear, so they arrive in WhatsApp the same way.
      const { copied } = await copyMedia(shown.filter((item) => chosen.has(item.key)));
      setStatus({ kind: "copied", count: copied });
    } catch (err) {
      setStatus({ kind: "failed", message: err instanceof Error ? err.message : "تعذر النسخ." });
    }
  };

  return (
    <details className="border border-line rounded-lg">
      <summary className="cursor-pointer text-center py-2 font-medium text-navy">
        {hasVideos ? "صور وفيديوهات العقار للإرسال" : "صور العقار للإرسال"} ({shown.length})
      </summary>
      <div className="p-2 border-t border-line">
        <div className="flex items-center justify-between gap-2 mb-2">
          <p className="text-xs font-normal text-slate-500">
            {shared ? "المختار هنا يتنسخ تلقائيًا مع زر الإرسال" : "اختر، انسخ، ثم الصق الكل في واتساب بـ Ctrl+V"}
          </p>
          <label className="flex shrink-0 cursor-pointer items-center gap-1.5 text-xs font-bold text-navy">
            <input
              type="checkbox"
              checked={allChosen}
              ref={(box) => {
                // Some photos chosen, not all: the box shows a dash.
                if (box) box.indeterminate = chosen.size > 0 && !allChosen;
              }}
              onChange={chooseAll}
              className="size-4 accent-navy"
            />
            تحديد الكل
          </label>
        </div>
        <div className="grid grid-cols-3 gap-2">
          {shown.map((item, index) => {
            const isChosen = chosen.has(item.key);
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => toggle(item.key)}
                aria-pressed={isChosen}
                aria-label={item.kind === "video" ? `الفيديو ${index + 1 - imageCount}` : `الصورة ${index + 1}`}
                className={`relative aspect-square rounded-lg overflow-hidden bg-slate-200 transition ring-offset-1 ${
                  isChosen ? "ring-2 ring-navy" : "opacity-50 hover:opacity-80"
                }`}
              >
                {item.kind === "video" ? (
                  <>
                    {/* Its first frame as a thumbnail; it doesn't play here. */}
                    <video src={`${item.url}#t=0.5`} muted preload="metadata" className="absolute inset-0 size-full object-cover" />
                    <span aria-hidden className="absolute inset-0 flex items-center justify-center">
                      <span className="flex size-8 items-center justify-center rounded-full bg-black/60 text-sm text-white">
                        &#9654;
                      </span>
                    </span>
                  </>
                ) : (
                  <Image src={item.url} alt="" fill sizes="120px" className="object-cover" />
                )}
                <span
                  aria-hidden
                  className={`absolute top-1 right-1 flex size-5 items-center justify-center rounded-full border-2 text-[10px] font-bold ${
                    isChosen ? "border-navy bg-navy text-white" : "border-white bg-white/70 text-transparent"
                  }`}
                >
                  ✓
                </span>
              </button>
            );
          })}
        </div>
        <button
          type="button"
          onClick={copy}
          disabled={chosen.size === 0 || status.kind === "copying"}
          className="mt-2 w-full rounded-lg bg-navy py-2 text-sm font-bold text-white transition hover:bg-slate-800 disabled:opacity-50"
        >
          {status.kind === "copying"
            ? "جارٍ النسخ…"
            : chosen.size === 1
              ? "نسخ الملف المختار"
              : `نسخ ${chosen.size} ملفات معاً`}
        </button>
        <p role="status" className="mt-2 text-xs font-medium empty:hidden">
          {status.kind === "copied" && (
            <span className="text-green-700">
              تم نسخ {status.count} {status.count === 1 ? "ملف" : "ملفات"}. الصقها في محادثة واتساب بـ Ctrl+V
            </span>
          )}
          {status.kind === "failed" && <span className="text-red-600">{status.message}</span>}
        </p>
      </div>
    </details>
  );
}
