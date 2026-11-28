import type { Metadata } from "next";
import { IBM_Plex_Sans_Arabic } from "next/font/google";
import { BRAND_NAME } from "@/lib/brand";
import "./globals.css";

// One family for everything: built for interfaces, steady in long tables of prices and
// districts, and its bold carries a headline without a second, decorative face.
const plexArabic = IBM_Plex_Sans_Arabic({
  variable: "--font-plex-arabic",
  subsets: ["arabic", "latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const metadata: Metadata = {
  // A page gives its own name and the brand follows it, so open tabs and history tell pages apart.
  title: { default: BRAND_NAME, template: `%s | ${BRAND_NAME}` },
  description: "عقارات للبيع والإيجار في مدينة الرياض.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ar" dir="rtl" className={`${plexArabic.variable} h-full`}>
      <body className="min-h-full flex flex-col bg-background text-foreground antialiased">
        {children}
      </body>
    </html>
  );
}
