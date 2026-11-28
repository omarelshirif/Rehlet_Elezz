import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { hasSessionCookies, isStoredStaff } from "@/lib/api-server";
import EmployeeNav from "@/components/EmployeeNav";

// Each staff page names itself, so browser tabs and history tell them apart.
export const metadata: Metadata = {
  title: { template: "%s | لوحة الموظف", default: "لوحة الموظف" },
};

export default async function EmployeeLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const loggedIn = await hasSessionCookies();
  if (!loggedIn) {
    redirect("/login");
  }
  if (!(await isStoredStaff())) {
    redirect("/");
  }

  return (
    <div className="flex-1 flex flex-col lg:flex-row min-w-0">
      <EmployeeNav />
      <main className="flex-1 min-w-0">{children}</main>
    </div>
  );
}
