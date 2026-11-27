import { sendSignedInHome } from "@/lib/api-server";

/** Someone already signed in has no use for this page. */
export default async function SignedOutOnlyLayout({ children }: { children: React.ReactNode }) {
  await sendSignedInHome();
  return children;
}
