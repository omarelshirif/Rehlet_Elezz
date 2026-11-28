import type { Metadata } from "next";
import { notFound } from "next/navigation";

export const metadata: Metadata = { title: "الصفحة غير موجودة" };

/**
 * Every address no other page answers. Without this, an unknown address gets the root
 * not-found page, which is drawn outside this group's layout: no bar, no footer, no way on.
 * Answering here and saying "not found" shows this group's own not-found page inside them.
 */
export default function UnknownAddress(): never {
  notFound();
}
