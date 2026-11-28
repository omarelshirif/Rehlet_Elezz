import type { Metadata } from "next";
import SmartMatchesList from "@/components/SmartMatchesList";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "توافقات الوسطاء" };

export default function BrokerMatchesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  return <SmartMatchesList kind="broker" title="توافقات الوسطاء" basePath="/employee/broker-matches" searchParams={searchParams} />;
}
