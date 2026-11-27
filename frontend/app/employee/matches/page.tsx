import SmartMatchesList from "@/components/SmartMatchesList";

export const dynamic = "force-dynamic";

export default function EmployeeMatchesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  return <SmartMatchesList kind="ad" title="التوافقات الذكية" basePath="/employee/matches" searchParams={searchParams} />;
}
