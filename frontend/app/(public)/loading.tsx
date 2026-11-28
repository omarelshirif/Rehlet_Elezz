"use client";

import { usePathname } from "next/navigation";
import { AccountSkeleton, FormSkeleton, ListSkeleton, PropertySkeleton } from "@/components/PageSkeletons";

/**
 * What shows the moment a visitor follows a link, until the page they asked for arrives. This
 * one file waits for every page of the site, so it draws the outline of the page being opened,
 * not always the list's.
 */
export default function PublicLoading() {
  const pathname = usePathname();
  if (pathname === "/") return <ListSkeleton />;
  if (pathname.startsWith("/properties/")) return <PropertySkeleton />;
  if (pathname.startsWith("/account")) return <AccountSkeleton />;
  return <FormSkeleton />;
}
