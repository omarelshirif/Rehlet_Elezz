"use client";

import { useState } from "react";
import Image from "next/image";
import type { PropertyImage } from "@/lib/types";

const MAX_SHOWN = 10;

// A WhatsApp link can only carry text, so images go to the chat by copy and paste.
// Browsers only put PNG on the clipboard, and this route is same-origin, so a canvas can read it.
async function toPng(url: string): Promise<Blob> {
  const res = await fetch(`/_next/image?url=${encodeURIComponent(url)}&w=1080&q=75`);
  if (!res.ok) throw new Error(`status ${res.status}`);
  const bitmap = await createImageBitmap(await res.blob());
  const canvas = document.createElement("canvas");
  canvas.width = bitmap.width;
  canvas.height = bitmap.height;
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0);
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("no image"))), "image/png");
  });
}

export default function PropertyImagesCopy({ images }: { images: PropertyImage[] }) {
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);

  const copy = async (image: PropertyImage) => {
    setFailed(false);
    setCopiedId(null);
    try {
      // A pending blob, so the browser still counts this as part of the click.
      await navigator.clipboard.write([new ClipboardItem({ "image/png": toPng(image.url) })]);
      setCopiedId(image.id);
    } catch {
      setFailed(true);
    }
  };

  return (
    <details className="border border-line rounded-lg">
      <summary className="cursor-pointer text-center py-2 font-medium text-navy">
        صور العقار للإرسال ({Math.min(images.length, MAX_SHOWN)})
      </summary>
      <div className="p-2 border-t border-line">
        <p className="text-xs font-normal text-slate-500 mb-2">
          اضغط على الصورة لنسخها، ثم الصقها في محادثة واتساب بـ Ctrl+V
        </p>
        <div className="grid grid-cols-3 gap-2">
          {images.slice(0, MAX_SHOWN).map((image, index) => (
            <button
              key={image.id}
              type="button"
              onClick={() => copy(image)}
              aria-label={`نسخ الصورة ${index + 1}`}
              className="relative aspect-square rounded-lg overflow-hidden bg-slate-200 hover:opacity-80 transition"
            >
              <Image src={image.url} alt="" fill sizes="120px" className="object-cover" />
              {copiedId === image.id && (
                <span className="absolute inset-0 flex items-center justify-center bg-green-600/80 text-white text-xs font-bold">
                  تم النسخ
                </span>
              )}
            </button>
          ))}
        </div>
        {failed && (
          <p className="text-red-600 text-xs font-medium mt-2">
            تعذر نسخ الصورة. افتح المنصة من Chrome وحاول مرة أخرى.
          </p>
        )}
      </div>
    </details>
  );
}
