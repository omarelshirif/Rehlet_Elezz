import type { Metadata } from "next";
import SmartMatchesList from "@/components/SmartMatchesList";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "توافقات الملاك" };

export default function OwnerMatchesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  return <SmartMatchesList kind="owner" title="توافقات الملاك" basePath="/employee/owner-matches" searchParams={searchParams} />;
}
