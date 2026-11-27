import EmployeePropertiesList from "@/components/EmployeePropertiesList";

export const dynamic = "force-dynamic";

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
