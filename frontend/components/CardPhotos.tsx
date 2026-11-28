"use client";

import { useState } from "react";
import Image from "next/image";
import ImageLightbox from "@/components/ImageLightbox";
import VideoTile from "@/components/VideoTile";
import type { PropertyImage, PropertyVideo } from "@/lib/types";

/** A listing card's photo: a click opens it whole, to go through all the listing's photos and videos.
 * A listing with videos and no photo shows that it has a video, and opens on it.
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
  mainImage: string | null;
  title: string;
  sizes: string;
}) {
  const [open, setOpen] = useState(false);
  // A listing known only by its main photo still opens.
  const all = images.length > 0 || !mainImage ? images : [{ id: 0, url: mainImage }];
  const startAt = Math.max(0, all.findIndex((image) => image.url === mainImage));
  const counts = [
    all.length > 0 ? `${all.length} صور` : null,
    videos.length > 0 ? `${videos.length} فيديو` : null,
  ].filter(Boolean);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={`عرض ${mainImage ? "صور" : "فيديو"} ${title}`}
        className="absolute inset-0 cursor-zoom-in"
      >
        {mainImage ? <Image src={mainImage} alt={title} fill sizes={sizes} className="object-cover" /> : <VideoTile />}
        {all.length + videos.length > 1 && (
          <span className="absolute bottom-3 left-3 rounded-full bg-black/60 px-2 py-0.5 text-xs font-medium text-white">
            {counts.join(" · ")}
          </span>
        )}
      </button>
      {open && <ImageLightbox images={all} videos={videos} title={title} startAt={startAt} onClose={() => setOpen(false)} />}
    </>
  );
}
