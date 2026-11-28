import type { Metadata } from "next";
import EmployeePropertiesList from "@/components/EmployeePropertiesList";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "عقارات الملاك" };

type SearchParams = Promise<{
  type?: string;
  page?: string;
  q?: string;
  assigned?: string;
  hidden?: string;
  sort?: string;
  page_size?: string;
}>;

export default function OwnerPropertiesPage({ searchParams }: { searchParams: SearchParams }) {
  return <EmployeePropertiesList kind="owner" title="عقارات الملاك" basePath="/employee/owner-properties" searchParams={searchParams} />;
}
