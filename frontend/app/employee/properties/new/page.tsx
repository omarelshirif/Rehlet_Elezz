import type { Metadata } from "next";
import EmployeePropertyForm from "@/components/EmployeePropertyForm";
import { employeeFetch } from "@/lib/api-server";
import type { RequestFormOptions, StaffMember } from "@/lib/types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "إضافة عقار" };

export default async function NewPropertyPage() {
  // Asked on the server: an ended session goes to the sign-in page before anything is typed,
  // and the cities and districts are there when the form opens.
  const [options, staff] = await Promise.all([
    employeeFetch<RequestFormOptions>("/employee/request-options/"),
    employeeFetch<StaffMember[]>("/employee/staff/"),
  ]);

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-3xl mx-auto">
        <h1 className="page-title mb-6">إضافة عقار جديد</h1>
        <EmployeePropertyForm options={options} staff={staff} />
      </div>
    </div>
  );
}
