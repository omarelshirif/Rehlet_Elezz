"use client";

import { useState } from "react";
import Image from "next/image";
import ImageLightbox, { useSwipe } from "@/components/ImageLightbox";
import type { PropertyImage, PropertyVideo } from "@/lib/types";

export default function ImageGallery({
  images,
  videos,
  title,
}: {
  images: PropertyImage[];
  /** Shown in the full-screen view, after the photos. */
  videos?: PropertyVideo[];
  title: string;
}) {
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const swipe = useSwipe((by) => setActive((current) => (current + by + images.length) % images.length));
  const shown = images[active];

  if (!shown) {
    // The videos are shown under this: they stand in for the photos.
    if (videos?.length) return null;
    return (
      <div className="w-full aspect-[16/10] rounded-xl bg-slate-200 flex items-center justify-center text-slate-500 font-medium">
        لا توجد صور لهذا العقار
      </div>
    );
  }

  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen(true)}
        {...swipe}
        aria-label={`عرض الصورة ${active + 1} من ${images.length} كاملة`}
        className="relative block w-full aspect-[16/10] rounded-xl overflow-hidden bg-slate-200 cursor-zoom-in"
      >
        <Image
          src={shown.url}
          alt={title}
          fill
          sizes="(max-width: 1024px) 100vw, 66vw"
          className="object-cover"
          // The listing's first photo is the largest thing on the page, so it starts loading
          // with the page. The others are fetched when asked for.
          preload={active === 0}
        />
      </button>
      {/* A new one each time it opens, so it starts at the photo that was clicked. */}
      {open && <ImageLightbox images={images} videos={videos} title={title} startAt={active} onClose={() => setOpen(false)} />}
      {images.length > 1 && (
        <div className="flex gap-3 mt-3 overflow-x-auto pb-1">
          {images.map((img, idx) => (
            <button
              key={img.id}
              type="button"
              onClick={() => setActive(idx)}
              aria-label={`الصورة ${idx + 1} من ${images.length}`}
              aria-current={idx === active ? "true" : undefined}
              className={`relative shrink-0 w-24 h-20 rounded-lg overflow-hidden border-2 transition ${
                idx === active ? "border-gold" : "border-transparent opacity-70"
              }`}
            >
              {/* The button carries the name; the picture would only repeat it. */}
              <Image src={img.url} alt="" fill className="object-cover" sizes="96px" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
