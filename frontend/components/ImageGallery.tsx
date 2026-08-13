"use client";

import { useState } from "react";
import Image from "next/image";
import type { PropertyImage } from "@/lib/types";

export default function ImageGallery({
  images,
  title,
}: {
  images: PropertyImage[];
  title: string;
}) {
  const [active, setActive] = useState(0);

  if (images.length === 0) {
    return (
      <div className="w-full aspect-[16/10] rounded-2xl bg-slate-200 flex items-center justify-center text-slate-400 font-bold">
        لا توجد صور لهذا العقار
      </div>
    );
  }

  return (
    <div>
      <div className="relative w-full aspect-[16/10] rounded-2xl overflow-hidden bg-slate-200">
        <Image
          src={images[active].url}
          alt={title}
          fill
          sizes="(max-width: 1024px) 100vw, 66vw"
          className="object-cover"
          priority
        />
      </div>
      {images.length > 1 && (
        <div className="flex gap-3 mt-3 overflow-x-auto pb-1">
          {images.map((img, idx) => (
            <button
              key={img.id}
              type="button"
              onClick={() => setActive(idx)}
              className={`relative shrink-0 w-24 h-20 rounded-xl overflow-hidden border-2 transition ${
                idx === active ? "border-gold" : "border-transparent opacity-70"
              }`}
            >
              <Image src={img.url} alt={`${title} ${idx + 1}`} fill className="object-cover" sizes="96px" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
