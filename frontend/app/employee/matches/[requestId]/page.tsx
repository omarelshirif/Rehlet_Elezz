import { cache } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError, getWhatsappStatus } from "@/lib/api-server";
import type { RequestMatchesResponse } from "@/lib/types";
import EmployeeMatchCard from "@/components/EmployeeMatchCard";
import EmployeeParamSelect from "@/components/EmployeeParamSelect";
import EmployeeRequestSummary from "@/components/EmployeeRequestSummary";
import EmployeeWhatsappState from "@/components/EmployeeWhatsappState";
import SortSelect from "@/components/SortSelect";
import WhatsappQueue from "@/components/WhatsappQueue";
import { editRequestHref, hrefWith } from "@/lib/list-params";

export const dynamic = "force-dynamic";

const SORT_OPTIONS = [
  { value: "-score", label: "الأعلى توافقًا" },
  { value: "-date", label: "تاريخ العرض: الأحدث" },
  { value: "date", label: "تاريخ العرض: الأقدم" },
  { value: "price", label: "السعر: الأقل أولًا" },
  { value: "-price", label: "السعر: الأعلى أولًا" },
  { value: "-area", label: "المساحة: الأكبر أولًا" },
] as const;
const DEFAULT_SORT = "-score";
// The request's matches with each kind of listing are separate lists, as on the three match
// pages: public ads when the address names no kind.
const KIND_TABS = [
  { kind: undefined, label: "العقارات" },
  { kind: "owner", label: "عقارات الملاك" },
  { kind: "broker", label: "عقارات الوسطاء" },
] as const;
const KIND_LABELS: Record<string, string> = { owner: "من عقارات الملاك", broker: "من عقارات الوسطاء" };
// The match list each kind belongs to, to return to once the request is deleted.
const MATCH_LISTS: Record<string, string> = {
  "": "/employee/matches",
  owner: "/employee/owner-matches",
  broker: "/employee/broker-matches",
};

type SearchParams = { show?: string; sort?: string; kind?: string; ours?: string; unsent?: string; district?: string };

/** What the address asks for, with anything it can't mean left out. */
function readView(sp: SearchParams) {
  const kind = sp.kind && sp.kind in KIND_LABELS ? sp.kind : undefined;
  const sort: string = SORT_OPTIONS.find((option) => option.value === sp.sort)?.value ?? DEFAULT_SORT;
  // Our own listings only; they're never owners' or brokers' listings, so not on those pages.
  const oursOnly = sp.ours === "yes" && !kind;
  return {
    kind,
    sort,
    oursOnly,
    showAll: sp.show === "all",
    unsentOnly: sp.unsent === "1",
    district: sp.district?.trim() || undefined,
  };
}

// Asked once per page view, though both the tab's title and the page read it.
const loadMatches = cache((requestId: string, query: string) =>
  employeeFetch<RequestMatchesResponse>(`/employee/requests/${requestId}/matches/${query}`)
);

function matchesQuery(view: ReturnType<typeof readView>): string {
  return hrefWith({
    kind: view.kind,
    show: view.showAll ? "all" : undefined,
    ours: view.oursOnly ? "yes" : undefined,
    sort: view.sort,
  });
}

type PageProps = { params: Promise<{ requestId: string }>; searchParams: Promise<SearchParams> };

export async function generateMetadata({ params, searchParams }: PageProps): Promise<Metadata> {
  const { requestId } = await params;
  try {
    const data = await loadMatches(requestId, matchesQuery(readView(await searchParams)));
    const name = data.property_request.customer?.name;
    return { title: name ? `توافقات ${name}` : "توافقات الطلب" };
  } catch {
    // The page itself answers a missing request or an ended session.
    return { title: "توافقات الطلب" };
  }
}

export default async function RequestMatchesPage({ params, searchParams }: PageProps) {
  const { requestId } = await params;
  const view = readView(await searchParams);
  const { kind, sort, oursOnly, showAll, unsentOnly } = view;
  // What every link on the page keeps, the list's default sort left out of the address.
  const keep = {
    kind,
    show: showAll ? "all" : undefined,
    sort: sort === DEFAULT_SORT ? undefined : sort,
    ours: oursOnly ? "yes" : undefined,
    unsent: unsentOnly ? "1" : undefined,
    district: view.district,
  };
  const pagePath = `/employee/matches/${requestId}`;
  // Asked beside the matches, not after them: it is one line above the send buttons.
  const whatsapp = getWhatsappStatus();
  let data: RequestMatchesResponse;
  try {
    data = await loadMatches(requestId, matchesQuery(view));
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }

  const req = data.property_request;
  // Staff deleted it: its own page answers "not found" while its matches still open here.
  const removed = req.hidden_by_staff === true;

  // The page holds the best matches the server sends (up to 100): these two narrow what is
  // shown of them, without another trip to the server.
  const districts = new Map<string, number>();
  for (const match of data.matches) {
    const name = match.property.district?.trim();
    if (name) districts.set(name, (districts.get(name) ?? 0) + 1);
  }
  const district = view.district && districts.has(view.district) ? view.district : undefined;
  const shown = data.matches.filter(
    (match) => (!unsentOnly || !match.is_sent_to_customer) && (!district || match.property.district?.trim() === district)
  );
  const sentCount = data.matches.filter((match) => match.is_sent_to_customer).length;
  const narrowed = shown.length < data.matches.length;

  // What can go to the customer together: not sent yet, still up, and a number to send to.
  const unsent = removed
    ? []
    : shown.filter(
        (match) => !match.is_sent_to_customer && match.property.is_active !== false && match.whatsapp_link
      );

  return (
    <div className="container mx-auto px-4 py-10">
      <EmployeeRequestSummary
        request={req}
        editHref={editRequestHref(req.id, `${pagePath}${hrefWith(keep).replace(/^\?$/, "")}`)}
        afterDelete={MATCH_LISTS[kind ?? ""] ?? "/employee/matches"}
      />

      {/* Opened from an owner's or broker's listing, the page shows that kind; the tabs reach the other two. */}
      <div className="flex flex-wrap gap-3 mb-4">
        {KIND_TABS.map((tab) => (
          <Link
            key={tab.label}
            href={`${pagePath}${hrefWith({ kind: tab.kind }).replace(/^\?$/, "")}`}
            aria-current={tab.kind === kind ? "page" : undefined}
            className={`tab ${tab.kind === kind ? "is-on" : ""}`}
          >
            التوافقات مع {tab.label}
          </Link>
        ))}
      </div>

      <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
        <h2 className="text-xl font-bold text-navy">
          العقارات المتوافقة {kind && KIND_LABELS[kind]}
          {oursOnly && " من عقاراتنا"} ({data.total_matches.toLocaleString("en-US")})
          {data.total_matches > data.matches.length && (
            <span className="text-sm font-medium text-slate-500">
              {" "}
              {sort === DEFAULT_SORT
                ? `· الأفضل ${data.matches.length} من حيث التوافق`
                : `· أول ${data.matches.length} حسب الترتيب المختار`}
            </span>
          )}
        </h2>
        <div className="flex items-center gap-2 flex-wrap">
          {!kind && (oursOnly || (data.our_matches ?? 0) > 0) && (
            <Link
              href={`${pagePath}${hrefWith({ ...keep, ours: oursOnly ? undefined : "yes" })}`}
              aria-pressed={oursOnly}
              className={`chip ${oursOnly ? "is-on" : ""}`}
            >
              عقاراتنا فقط ({data.our_matches ?? 0})
            </Link>
          )}
          {(unsentOnly || sentCount > 0) && (
            <Link
              href={`${pagePath}${hrefWith({ ...keep, unsent: unsentOnly ? undefined : "1" }).replace(/^\?$/, "")}`}
              aria-pressed={unsentOnly}
              className={`chip ${unsentOnly ? "is-on" : ""}`}
            >
              إخفاء ما أُرسل ({sentCount})
            </Link>
          )}
          {districts.size > 1 && (
            <EmployeeParamSelect
              name="district"
              label="الحي"
              value={district ?? ""}
              keep={keep}
              options={[
                { value: "", label: "كل الأحياء" },
                ...[...districts.entries()]
                  .sort((first, second) => second[1] - first[1])
                  .map(([name, count]) => ({ value: name, label: `${name} (${count})` })),
              ]}
            />
          )}
          {data.matches.length > 1 && <SortSelect options={SORT_OPTIONS} sort={sort} keep={keep} />}
        </div>
      </div>
      {narrowed && (
        <p className="text-sm font-normal text-slate-500 mb-4">
          المعروض {shown.length} من {data.matches.length}
          {data.total_matches > data.matches.length && " (الفلترة هنا على ما حُمّل في الصفحة فقط)"}.{" "}
          <Link
            href={`${pagePath}${hrefWith({ ...keep, unsent: undefined, district: undefined }).replace(/^\?$/, "")}`}
            className="text-navy font-medium underline"
          >
            عرض الكل
          </Link>
        </p>
      )}
      {data.hidden_matches > 0 && (
        <p className="text-sm font-normal text-slate-500 mb-4">
          {showAll
            ? `يشمل ${data.hidden_matches} توافق مخفي عادةً لأنه ضعيف أو عقاره بدون صور تُعرض ولا فيديو (غير الأراضي). `
            : `تم إخفاء ${data.hidden_matches} توافق ضعيف أو عقاره بدون صور تُعرض ولا فيديو (غير الأراضي). `}
          <Link
            href={`${pagePath}${hrefWith({ ...keep, show: showAll ? undefined : "all" })}`}
            className="text-navy font-medium underline"
          >
            {showAll ? "إخفاؤها" : "عرض الكل"}
          </Link>
        </p>
      )}

      {unsent.length > 1 && (
        <details className="mb-6">
          <summary className="chip cursor-pointer">
            إرسال عدة عقارات في رسالة واحدة ({unsent.length} لم تُرسل)
          </summary>
          <div className="mt-3">
            <WhatsappQueue
              // Starts over when the list of what is still unsent changes.
              key={unsent.map((match) => match.id).join("-")}
              combineForRequestId={req.id}
              items={unsent.map((match) => ({
                matchId: match.id,
                title: match.property.title,
                score: match.match_score,
                href: match.whatsapp_link ?? "",
                images: match.property_images,
                videos: match.property_videos,
              }))}
            />
          </div>
        </details>
      )}

      {!removed && shown.some((match) => match.whatsapp_link) && (
        <EmployeeWhatsappState status={await whatsapp} className="mb-4" />
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {shown.map((match) => (
          <EmployeeMatchCard key={match.id} match={match} requestLink={req.link} canSend={!removed} />
        ))}
        {shown.length === 0 && (
          <div className="col-span-full text-center text-slate-500 font-medium py-16">
            {narrowed ? "لا توجد عقارات بهذه الفلترة" : "لا توجد عقارات متوافقة مع هذا الطلب حالياً"}
          </div>
        )}
      </div>
    </div>
  );
}
