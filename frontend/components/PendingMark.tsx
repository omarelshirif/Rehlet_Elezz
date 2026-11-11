"use client";

import { useLinkStatus } from "next/link";

/** A small spinner over the link that was clicked, while its page loads. Goes inside a <Link>
 * with `relative` on it. Always rendered and only faded in, so nothing shifts; the short delay
 * keeps it from flashing on fast loads. */
export default function PendingMark({ background = "bg-inherit" }: { background?: string }) {
  const { pending } = useLinkStatus();
  return (
    <span
      aria-hidden
      className={`pointer-events-none absolute inset-0 flex items-center justify-center rounded-[inherit] ${background} transition-opacity ${
        pending ? "opacity-100 delay-100" : "opacity-0"
      }`}
    >
      <Spinner />
    </span>
  );
}

export function Spinner({ className = "" }: { className?: string }) {
  return (
    <span
      className={`inline-block size-4 rounded-full border-2 border-current border-e-transparent animate-spin ${className}`}
    />
  );
}
