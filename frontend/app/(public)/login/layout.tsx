import type { Metadata } from "next";
import { sendSignedInHome } from "@/lib/api-server";

// The page itself is a Client Component, which can't name its tab.
export const metadata: Metadata = { title: "تسجيل الدخول" };

/** Someone already signed in has no use for this page. */
export default async function SignedOutOnlyLayout({ children }: { children: React.ReactNode }) {
  await sendSignedInHome();
  return children;
}
