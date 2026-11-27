"use client";

import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import Image from "next/image";
import type { PropertyImage, PropertyVideo } from "@/lib/types";

interface Props {
  images: readonly PropertyImage[];
  videos?: readonly PropertyVideo[];
  title: string;
  startAt: number;
  onClose: () => void;
}

const ARROW =
  "absolute top-1/2 -translate-y-1/2 flex size-12 items-center justify-center rounded-full bg-white/15 text-3xl text-white transition hover:bg-white/30";

/** One photo or video at a time over the whole screen, whole and uncropped, going round a
 * listing's photos and then its videos with the arrows on screen or on the keyboard. Escape or
 * a click outside closes it. */
export default function ImageLightbox({ images, videos = [], title, startAt, onClose }: Props) {
  const [index, setIndex] = useState(startAt);
  const count = images.length + videos.length;
  const step = useCallback((by: number) => setIndex((current) => (current + by + count) % count), [count]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      // The page reads right to left, so the next photo is to the left.
      else if (event.key === "ArrowLeft") step(1);
      else if (event.key === "ArrowRight") step(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, step]);

  const image = images[index];
  const video = videos[index - images.length];
  if (!image && !video) return null;

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`صور ${title}`}
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/90"
    >
      <div onClick={(event) => event.stopPropagation()} className="relative h-[85vh] w-[min(92vw,1400px)]">
        {image ? (
          <Image
            key={image.id}
            src={image.url}
            alt={`${title} ${index + 1}`}
            fill
            sizes="100vw"
            className="object-contain"
            priority
          />
        ) : (
          video && (
            // A new player for each video, so the one left behind stops.
            <video key={video.id} src={video.url} controls autoPlay className="absolute inset-0 size-full object-contain" />
          )
        )}
      </div>
      <button
        type="button"
        onClick={onClose}
        aria-label="إغلاق"
        className="absolute top-4 left-4 flex size-11 items-center justify-center rounded-full bg-white/15 text-2xl text-white transition hover:bg-white/30"
      >
        ×
      </button>
      {count > 1 && (
        <>
          <button
            type="button"
            aria-label="السابق"
            onClick={(event) => {
              event.stopPropagation();
              step(-1);
            }}
            className={`${ARROW} right-3`}
          >
            ›
          </button>
          <button
            type="button"
            aria-label="التالي"
            onClick={(event) => {
              event.stopPropagation();
              step(1);
            }}
            className={`${ARROW} left-3`}
          >
            ‹
          </button>
          <span dir="ltr" className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-full bg-white/15 px-4 py-1 text-sm font-medium text-white">
            {index + 1} / {count}
          </span>
        </>
      )}
    </div>,
    document.body,
  );
}
