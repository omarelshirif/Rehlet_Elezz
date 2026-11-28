import type { Metadata } from "next";
import SyncPanel from "@/components/SyncPanel";
import { employeeFetch } from "@/lib/api-server";
import type { SyncStatus } from "@/lib/sync";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: "مزامنة البيانات" };

/** The status and the moment it was read, which the panel's "قبل 5 دقائق" is counted from. */
async function loadStatus(): Promise<{ status: SyncStatus; readAt: number }> {
  const status = await employeeFetch<SyncStatus>("/employee/sync/status/");
  return { status, readAt: Date.now() };
}

export default async function SyncPage() {
  // Asked on the server: an ended session goes to the sign-in page instead of a panel that
  // never fills, and the panel opens with its numbers in it.
  const { status, readAt } = await loadStatus();

  return (
    <div className="container mx-auto px-4 py-10">
      <SyncPanel initialStatus={status} initialNow={readAt} />
    </div>
  );
}
