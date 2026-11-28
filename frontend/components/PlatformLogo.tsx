import Link from "next/link";
import { PLATFORM_NAME, PLATFORM_TAGLINE } from "@/lib/brand";

/** The platform's own mark, for the staff side: a house of two halves that fit together, a
 * customer's request and the property that suits it. Customers keep seeing the agency's name
 * and emblem (BrandLogo). */
export default function PlatformLogo({ href = "/employee", onDark = false }: { href?: string; onDark?: boolean }) {
  return (
    <Link href={href} className="flex items-center gap-3">
      <svg viewBox="0 0 83 84" aria-hidden="true" className="h-11 w-11 shrink-0">
        <polygon
          points="40,0 0,36 0,84 40,84 40,58 52,58 52,44 40,44"
          className={onDark ? "fill-white" : "fill-navy"}
        />
        <polygon
          points="40,0 80,36 80,84 40,84 40,60 52,60 52,42 40,42"
          transform="translate(3 0)"
          className="fill-gold"
        />
      </svg>
      <span className="flex flex-col leading-tight">
        <span className={`text-lg font-bold ${onDark ? "text-white" : "text-navy"}`}>{PLATFORM_NAME}</span>
        <span className={`text-xs ${onDark ? "text-gold" : "text-gold-deep"}`}>{PLATFORM_TAGLINE}</span>
      </span>
    </Link>
  );
}
