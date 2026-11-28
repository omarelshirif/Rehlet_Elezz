import type { PropertyVideo } from "@/lib/types";

/** The listing's videos under its photos; nothing when it has none. */
export default function PropertyVideos({
  videos,
  poster,
}: {
  videos?: PropertyVideo[];
  /** A photo of the listing to show until a video is played, in place of a black box. */
  poster?: string;
}) {
  if (!videos?.length) return null;
  return (
    <section aria-label="فيديوهات العقار" className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
      {videos.map((video) => (
        <video
          key={video.id}
          src={video.url}
          poster={poster}
          controls
          playsInline
          // Only its length and size are fetched until it is played: the page doesn't wait on the file.
          preload="metadata"
          className="w-full aspect-video rounded-xl bg-slate-900"
        />
      ))}
    </section>
  );
}
