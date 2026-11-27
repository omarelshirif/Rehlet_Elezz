"use client";

import { createContext, useContext, useState, type ReactNode } from "react";
import type { PropertyImage, PropertyVideo } from "@/lib/types";

// WhatsApp takes at most 30 photos and videos in one message.
export const MAX_MEDIA = 30;

export type MediaItem = { key: string; kind: "image" | "video"; id: number; url: string };

/** A listing's photos, then its videos, as WhatsApp gets them. */
export function mediaItems(images: PropertyImage[], videos: PropertyVideo[] = []): MediaItem[] {
  return [
    ...images.map((image) => ({ key: `i${image.id}`, kind: "image" as const, id: image.id, url: image.url })),
    ...videos.map((video) => ({ key: `v${video.id}`, kind: "video" as const, id: video.id, url: video.url })),
  ].slice(0, MAX_MEDIA);
}

/**
 * Puts these files on this PC's clipboard, in this order, and says how many made it. The server
 * does it (it runs on this same PC), because a browser can put only one image there. With
 * `paste`, it also presses Ctrl+V in WhatsApp a few seconds later, once the chat has opened.
 */
export async function copyMedia(items: MediaItem[], paste = false): Promise<{ copied: number; pasting: boolean }> {
  const res = await fetch("/api/employee/photos/copy", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      image_ids: items.filter((item) => item.kind === "image").map((item) => item.id),
      video_ids: items.filter((item) => item.kind === "video").map((item) => item.id),
      paste,
    }),
  });
  const data: { copied?: number; pasting?: boolean; detail?: string } = await res.json().catch(() => ({}));
  if (!res.ok || !data.copied) throw new Error(data.detail ?? "تعذر نسخ الصور.");
  return { copied: data.copied, pasting: Boolean(data.pasting) };
}

interface Selection {
  items: MediaItem[];
  chosen: Set<string>;
  setChosen: (update: (current: Set<string>) => Set<string>) => void;
}

const SelectionContext = createContext<Selection | null>(null);

/** The photos chosen in a copy box, shared with the send buttons next to it. */
export function useMediaSelection(): Selection | null {
  return useContext(SelectionContext);
}

/** The chosen photos and videos of one listing, shared by its copy box and send buttons. */
export function MediaSelectionProvider({
  images,
  videos,
  children,
}: {
  images: PropertyImage[];
  videos?: PropertyVideo[];
  children: ReactNode;
}) {
  const [items] = useState(() => mediaItems(images, videos));
  const [chosen, setChosenState] = useState<Set<string>>(() => new Set(items.map((item) => item.key)));
  return (
    <SelectionContext.Provider value={{ items, chosen, setChosen: setChosenState }}>{children}</SelectionContext.Provider>
  );
}
