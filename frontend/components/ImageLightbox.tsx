"use client";

import { useCallback, useEffect, useRef, useState, type TouchEvent } from "react";
import { createPortal } from "react-dom";
import Image from "next/image";
import { useDialogFocus } from "@/components/useDialogFocus";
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

// Shorter than this is a tap or a slip of the finger, not a swipe.
const SWIPE_PX = 40;

// The hook began here; what imports it from this file still finds it.
export { useDialogFocus };

/**
 * A finger dragged sideways across a row of photos, as a step forward or back. The page reads
 * right to left, so the next photo waits on the left and a drag to the right brings it in.
 * A drag that starts on a video is left to the video's own controls.
 */
export function useSwipe(onStep: (by: number) => void) {
  const startX = useRef<number | null>(null);
  return {
    onTouchStart: (event: TouchEvent) => {
      const onVideo = event.target instanceof HTMLVideoElement;
      startX.current = onVideo || event.touches.length !== 1 ? null : (event.touches[0]?.clientX ?? null);
    },
    onTouchEnd: (event: TouchEvent) => {
      const endX = event.changedTouches[0]?.clientX;
      if (startX.current === null || endX === undefined) return;
      const moved = endX - startX.current;
      startX.current = null;
      if (Math.abs(moved) >= SWIPE_PX) onStep(moved > 0 ? 1 : -1);
    },
  };
}

/** One photo or video at a time over the whole screen, whole and uncropped, going round a
 * listing's photos and then its videos with the arrows on screen or on the keyboard, or with a
 * swipe. Escape or a click outside closes it. */
export default function ImageLightbox({ images, videos = [], title, startAt, onClose }: Props) {
  const [index, setIndex] = useState(startAt);
  const count = images.length + videos.length;
  const step = useCallback((by: number) => setIndex((current) => (current + by + count) % count), [count]);
  const box = useRef<HTMLDivElement>(null);
  useDialogFocus(box);
  const swipe = useSwipe(step);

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
      ref={box}
      role="dialog"
      aria-modal="true"
      aria-label={`صور ${title}`}
      onClick={onClose}
      {...swipe}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/90"
    >
      {/* First in the dialog, so it is where the keyboard starts. */}
      <button
        type="button"
        onClick={onClose}
        aria-label="إغلاق"
        className="absolute top-4 end-4 z-10 flex size-11 items-center justify-center rounded-full bg-white/15 text-2xl text-white transition hover:bg-white/30"
      >
        ×
      </button>
      <div onClick={(event) => event.stopPropagation()} className="relative h-[85vh] w-[min(92vw,1400px)]">
        {image ? (
          <Image
            key={image.id}
            src={image.url}
            alt={`${title} ${index + 1}`}
            fill
            sizes="100vw"
            className="object-contain"
          />
        ) : (
          video && (
            // A new player for each video, so the one left behind stops.
            <video key={video.id} src={video.url} controls autoPlay className="absolute inset-0 size-full object-contain" />
          )
        )}
      </div>
      {count > 1 && (
        <>
          <button
            type="button"
            aria-label="السابق"
            onClick={(event) => {
              event.stopPropagation();
              step(-1);
            }}
            className={`${ARROW} start-3`}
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
            className={`${ARROW} end-3`}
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
