import { Suspense } from "react";
import BrandLogo from "@/components/BrandLogo";
import NavbarMenu from "@/components/NavbarMenu";
import {
  apiServerFetch,
  ApiServerError,
  getStoredUsername,
  hasSessionCookies,
  isStoredStaff,
} from "@/lib/api-server";

/**
 * The cookies outlive the session they were set for (a changed password, a refresh token past
 * its week), so Django is asked who this is. Only its "not signed in" counts as signed out:
 * while the service can't be reached, the name stays.
 */
async function isSignedIn(): Promise<boolean> {
  if (!(await hasSessionCookies())) return false;
  try {
    await apiServerFetch("/me/");
    return true;
  } catch (err) {
    return !(err instanceof ApiServerError && err.status === 401);
  }
}

export default async function Navbar() {
  const signedIn = await isSignedIn();
  const [username, isStaff] = signedIn ? await Promise.all([getStoredUsername(), isStoredStaff()]) : [null, false];

  return (
    <nav aria-label="القائمة الرئيسية" className="relative z-50 border-b border-line bg-white md:sticky md:top-0">
      <div className="container mx-auto flex flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-3">
        <BrandLogo />
        {/* The menu reads the address to mark the current link, which React wants inside Suspense. */}
        <Suspense fallback={null}>
          <NavbarMenu username={signedIn ? (username ?? "") : null} isStaff={isStaff} />
        </Suspense>
      </div>
    </nav>
  );
}
