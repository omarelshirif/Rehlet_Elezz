import { redirect } from "next/navigation";
import { hasSessionCookies } from "@/lib/api-server";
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

  return (
    <>
      <EmployeeNav />
      <main className="flex-1 bg-slate-50">{children}</main>
    </>
  );
}
