import type { Metadata } from "next";

// The page itself is a Client Component, which can't name its tab.
export const metadata: Metadata = { title: "كلمة المرور" };

export default function PasswordLayout({ children }: { children: React.ReactNode }) {
  return children;
}
