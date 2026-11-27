import Image from "next/image";
import Link from "next/link";
import { BRAND_SHORT, BRAND_TAGLINE } from "@/lib/brand";

export default function BrandLogo({ href = "/", onDark = false }: { href?: string; onDark?: boolean }) {
  return (
    <Link href={href} className="flex items-center gap-3">
      {/* The emblem is drawn on white, so it keeps a white tile on dark backgrounds too. */}
      <span className="flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-white">
        <Image src="/brand/emblem.png" alt="" width={48} height={48} priority className="size-12" />
      </span>
      <span className="flex flex-col leading-tight">
        <span className={`text-lg font-bold ${onDark ? "text-white" : "text-navy"}`}>{BRAND_SHORT}</span>
        <span className={`text-xs ${onDark ? "text-gold" : "text-gold-deep"}`}>{BRAND_TAGLINE}</span>
      </span>
    </Link>
  );
}
