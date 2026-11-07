import { redirect } from "next/navigation";
import { hasSessionCookies, isStoredStaff } from "@/lib/api-server";
import EmployeeNav from "@/components/EmployeeNav";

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
