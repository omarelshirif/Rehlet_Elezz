import type { Metadata } from "next";
import { Reem_Kufi, Tajawal } from "next/font/google";
import { BRAND_NAME } from "@/lib/brand";
import "./globals.css";

const tajawal = Tajawal({
  variable: "--font-tajawal",
  subsets: ["arabic", "latin"],
  weight: ["400", "500", "700", "800"],
});

// Headings only: a geometric Kufi that answers the Najdi patterns, with Tajawal for reading.
const reemKufi = Reem_Kufi({
  variable: "--font-reem-kufi",
  subsets: ["arabic", "latin"],
  weight: ["500", "700"],
});

export const metadata: Metadata = {
  title: BRAND_NAME,
  description: "عقارات للبيع والإيجار في مدينة الرياض.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ar" dir="rtl" className={`${tajawal.variable} ${reemKufi.variable} h-full`}>
      <body className="min-h-full flex flex-col bg-background text-foreground antialiased">
        {children}
      </body>
    </html>
  );
}
