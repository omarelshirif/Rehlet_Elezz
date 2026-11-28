// The grey outlines a visitor sees while a page waits for its data. Each has the shape of the
// page it stands in for, so the real page lands where the outline was.

const BLOCK = "rounded-lg bg-slate-200 motion-safe:animate-pulse";

/** Said to screen readers once, in place of the outline they can't see. */
function Loading({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div role="status" className={className}>
      <span className="sr-only">جارِ التحميل…</span>
      <div aria-hidden="true">{children}</div>
    </div>
  );
}

function CardOutlines({ count }: { count: number }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="card overflow-hidden">
          <div className="aspect-[4/3] bg-slate-200 motion-safe:animate-pulse" />
          <div className="flex flex-col gap-3 p-4">
            <div className={`${BLOCK} h-6 w-1/2`} />
            <div className={`${BLOCK} h-4 w-4/5`} />
            <div className={`${BLOCK} h-4 w-2/5`} />
          </div>
        </div>
      ))}
    </div>
  );
}

/** A grid of listing cards on its own: the account's lists, under the tabs that are already drawn. */
export function CardsSkeleton({ count = 4 }: { count?: number }) {
  return (
    <Loading>
      <CardOutlines count={count} />
    </Loading>
  );
}

/** The list of listings: its heading, the search box and the cards. */
export function ListSkeleton() {
  return (
    <Loading className="container mx-auto px-4 pt-8 pb-10">
      <div className={`${BLOCK} h-8 w-44 mb-5`} />
      <div className={`${BLOCK} h-28 mb-8 rounded-xl`} />
      <div className={`${BLOCK} h-6 w-36 mb-4`} />
      <CardOutlines count={8} />
    </Loading>
  );
}

/** One listing: the photo, its title and price, and the contact card beside them. */
export function PropertySkeleton() {
  return (
    <Loading className="container mx-auto px-4 py-10">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2">
          <div className={`${BLOCK} aspect-[16/10] rounded-xl`} />
          <div className={`${BLOCK} h-8 w-2/3 mt-8`} />
          <div className={`${BLOCK} h-4 w-1/3 mt-3`} />
          <div className={`${BLOCK} h-8 w-40 mt-5`} />
          <div className={`${BLOCK} h-24 mt-6`} />
        </div>
        <div className={`${BLOCK} h-72 rounded-xl`} />
      </div>
    </Loading>
  );
}

/** The account pages before their layout arrives: the heading, the tabs and a list. */
export function AccountSkeleton() {
  return (
    <Loading className="container mx-auto px-4 py-10">
      <div className={`${BLOCK} h-8 w-28 mb-3`} />
      <div className={`${BLOCK} h-4 w-24 mb-6`} />
      <div className={`${BLOCK} h-10 w-full max-w-md mb-8`} />
      <CardOutlines count={4} />
    </Loading>
  );
}

/** A page that is one form in the middle: the request form, sign-in and sign-up. */
export function FormSkeleton() {
  return (
    <Loading className="container mx-auto px-4 py-10">
      <div className="max-w-2xl mx-auto">
        <div className={`${BLOCK} h-8 w-56 mx-auto mb-3`} />
        <div className={`${BLOCK} h-4 w-72 max-w-full mx-auto mb-8`} />
        <div className={`${BLOCK} h-96 rounded-xl`} />
      </div>
    </Loading>
  );
}
