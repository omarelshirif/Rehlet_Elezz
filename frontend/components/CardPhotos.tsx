"use client";

import { useState } from "react";
import Image from "next/image";
import ImageLightbox from "@/components/ImageLightbox";
import type { PropertyImage, PropertyVideo } from "@/lib/types";

/** A listing card's photo: a click opens it whole, to go through all the listing's photos and videos.
 * Fills the box it is put in. */
export default function CardPhotos({
  images,
  videos = [],
  mainImage,
  title,
  sizes,
}: {
  images: readonly PropertyImage[];
  videos?: readonly PropertyVideo[];
  mainImage: string;
  title: string;
  sizes: string;
}) {
  const [open, setOpen] = useState(false);
  // A listing known only by its main photo still opens.
  const all = images.length > 0 ? images : [{ id: 0, url: mainImage }];
  const startAt = Math.max(0, all.findIndex((image) => image.url === mainImage));

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={`عرض صور ${title}`}
        className="absolute inset-0 cursor-zoom-in"
      >
        <Image src={mainImage} alt={title} fill sizes={sizes} className="object-cover" />
        {all.length + videos.length > 1 && (
          <span className="absolute bottom-3 left-3 rounded-full bg-black/60 px-2 py-0.5 text-xs font-medium text-white">
            {all.length} صور{videos.length > 0 && ` · ${videos.length} فيديو`}
          </span>
        )}
      </button>
      {open && <ImageLightbox images={all} videos={videos} title={title} startAt={startAt} onClose={() => setOpen(false)} />}
    </>
  );
}
