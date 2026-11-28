import type { Metadata } from "next";
import EmployeePropertiesList from "@/components/EmployeePropertiesList";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "العقارات" };

type SearchParams = Promise<{
  type?: string;
  page?: string;
  q?: string;
  assigned?: string;
  hidden?: string;
  sort?: string;
  page_size?: string;
}>;

export default function EmployeePropertiesPage({ searchParams }: { searchParams: SearchParams }) {
  return <EmployeePropertiesList kind="ad" title="العقارات" basePath="/employee/properties" searchParams={searchParams} />;
}
