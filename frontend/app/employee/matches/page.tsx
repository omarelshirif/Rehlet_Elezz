import type { Metadata } from "next";
import SmartMatchesList from "@/components/SmartMatchesList";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "التوافقات الذكية" };

export default function EmployeeMatchesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  return <SmartMatchesList kind="ad" title="التوافقات الذكية" basePath="/employee/matches" searchParams={searchParams} />;
}
