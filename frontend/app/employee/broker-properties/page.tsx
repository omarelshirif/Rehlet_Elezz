import type { Metadata } from "next";
import EmployeePropertiesList from "@/components/EmployeePropertiesList";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "عقارات الوسطاء" };

type SearchParams = Promise<{
  type?: string;
  page?: string;
  q?: string;
  assigned?: string;
  hidden?: string;
  sort?: string;
  page_size?: string;
}>;

export default function BrokerPropertiesPage({ searchParams }: { searchParams: SearchParams }) {
  return <EmployeePropertiesList kind="broker" title="عقارات الوسطاء" basePath="/employee/broker-properties" searchParams={searchParams} />;
}
