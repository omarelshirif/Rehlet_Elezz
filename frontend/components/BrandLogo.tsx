import Link from "next/link";
import { BRAND_SHORT, BRAND_TAGLINE } from "@/lib/brand";

export default function BrandLogo({ href = "/", onDark = false }: { href?: string; onDark?: boolean }) {
  return (
    <Link href={href} className="flex items-center gap-3">
      <svg viewBox="0 0 32 32" className="w-10 h-10 shrink-0" aria-hidden="true">
        <rect width="32" height="32" rx="7" fill={onDark ? "#ffffff" : "#0f172a"} />
        <path d="M6 16 16 7l10 9v1h-3v8h-5v-6h-4v6H9v-8H6z" fill={onDark ? "#0f172a" : "#c9a24b"} />
      </svg>
      <span className="flex flex-col leading-tight">
        <span className={`text-lg font-bold ${onDark ? "text-white" : "text-navy"}`}>{BRAND_SHORT}</span>
        <span className={`text-xs ${onDark ? "text-gold" : "text-gold-deep"}`}>{BRAND_TAGLINE}</span>
      </span>
    </Link>
  );
}
