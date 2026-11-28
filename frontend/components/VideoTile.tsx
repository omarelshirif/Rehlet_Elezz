/** What stands in for a card's photo when the listing has a video and no photos. Fills the box it is put in. */
export default function VideoTile() {
  return (
    <div className="w-full h-full flex flex-col items-center justify-center gap-2 bg-navy text-sm text-white">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-gold text-navy" aria-hidden="true">
        <svg viewBox="0 0 24 24" className="h-6 w-6" fill="currentColor">
          <path d="M8 5v14l11-7z" />
        </svg>
      </span>
      فيديو للعقار
    </div>
  );
}
