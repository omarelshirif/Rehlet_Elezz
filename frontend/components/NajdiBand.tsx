// The stepped crenellations along the top of Najdi mud-brick walls, as in old Riyadh and Diriyah.
// Drawn in the color of the area it rises from, so it reads as that area's roofline.
export default function NajdiBand({ color, className = "" }: { color: string; className?: string }) {
  return (
    <svg
      className={`block w-full h-4 ${className}`}
      preserveAspectRatio="none"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <pattern id={`najdi-${color.replace("#", "")}`} width="28" height="16" patternUnits="userSpaceOnUse">
          <path d="M0 16V12H4V8H8V4H12V0H16V4H20V8H24V12H28V16Z" fill={color} />
        </pattern>
      </defs>
      <rect width="100%" height="16" fill={`url(#najdi-${color.replace("#", "")})`} />
    </svg>
  );
}
