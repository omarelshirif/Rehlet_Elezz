import { redirect } from "next/navigation";
import AccountTabs from "@/components/AccountTabs";
import { getStoredUsername, hasSessionCookies } from "@/lib/api-server";

export default async function AccountLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  if (!(await hasSessionCookies())) redirect("/login");
  const username = await getStoredUsername();

  return (
    <div className="container mx-auto px-4 py-10">
      <h1 className="text-2xl font-bold text-navy mb-1">حسابي</h1>
      <p className="text-slate-500 font-normal mb-6">{username}</p>
      <AccountTabs />
      {children}
    </div>
  );
}
