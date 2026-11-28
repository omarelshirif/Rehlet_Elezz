import type { Metadata } from "next";
import EmployeeRequestForm from "@/components/EmployeeRequestForm";
import { employeeFetch } from "@/lib/api-server";
import type { RequestFormOptions, StaffMember } from "@/lib/types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "إضافة طلب" };

export default async function NewEmployeeRequestPage() {
  // Asked on the server: an ended session goes to the sign-in page before anything is typed,
  // and the menus are there when the form opens.
  const [options, staff] = await Promise.all([
    employeeFetch<RequestFormOptions>("/employee/request-options/"),
    employeeFetch<StaffMember[]>("/employee/staff/"),
  ]);

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="max-w-2xl mx-auto">
        <h1 className="page-title mb-6">إضافة طلب جديد</h1>
        <EmployeeRequestForm options={options} staff={staff} />
      </div>
    </div>
  );
}
