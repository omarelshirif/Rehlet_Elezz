"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

export default function LogoutButton({
  className,
}: {
  className?: string;
}) {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  const handleLogout = () => {
    startTransition(async () => {
      await fetch("/api/auth/logout", { method: "POST" });
      router.push("/");
      router.refresh();
    });
  };

  return (
    <button
      type="button"
      onClick={handleLogout}
      disabled={isPending}
      className={
        className ||
        "text-red-400 font-medium hover:text-red-300 bg-transparent border-none cursor-pointer text-sm disabled:opacity-50"
      }
    >
      {isPending ? "جارِ الخروج..." : "خروج"}
    </button>
  );
}
