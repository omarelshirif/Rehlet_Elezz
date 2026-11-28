import Link from "next/link";
import type { PropertyRequestItem } from "@/lib/types";

const number = (value: number): string => value.toLocaleString("en-US");

interface Props {
  request: PropertyRequestItem;
  /** The request's edit page, told where to return to. */
  editHref: string;
  /** False in the list of deleted requests: nothing there can be opened or edited. */
  linked?: boolean;
}

/** Where the work on a request stands, in its row of the list: how many listings fit it now,
 * how many of them went to the customer, and whether staff wrote notes. A request no listing
 * can ever fit says why instead, beside the way to fix it. */
export default function EmployeeRequestWork({ request, editHref, linked = true }: Props) {
  const matchesHref = `/employee/matches/${request.id}`;
  const { visible_matches: ads, owner_matches: owners = 0, broker_matches: brokers = 0, sent_matches: sent = 0 } = request;
  const others = [
    { label: "ملاك", count: owners, kind: "owner" },
    { label: "وسطاء", count: brokers, kind: "broker" },
  ].filter((item) => item.count > 0);

  return (
    <div className="flex min-w-32 flex-col items-start gap-1">
      {request.unmatchable_reason ? (
        <p className="text-xs text-slate-500">
          لا يمكن توفيقه: {request.unmatchable_reason}.
          {linked && (
            <Link href={editHref} className="ms-1 font-medium text-navy underline">
              تعديل
            </Link>
          )}
        </p>
      ) : ads === undefined ? (
        // An older API doesn't send the counts with the row.
        <span className="text-slate-500">—</span>
      ) : (
        <>
          <span className="font-bold text-navy tabular-nums">
            {linked ? (
              <Link href={matchesHref} className="hover:underline">
                {number(ads)}
              </Link>
            ) : (
              number(ads)
            )}{" "}
            <span className="text-xs font-normal text-slate-500">عقار مناسب</span>
          </span>
          {others.length > 0 && (
            <span className="flex flex-wrap gap-x-2 text-xs text-slate-500">
              {others.map((item) =>
                linked ? (
                  <Link key={item.kind} href={`${matchesHref}?kind=${item.kind}`} className="hover:text-navy hover:underline">
                    {item.label} {number(item.count)}
                  </Link>
                ) : (
                  <span key={item.kind}>
                    {item.label} {number(item.count)}
                  </span>
                )
              )}
            </span>
          )}
        </>
      )}
      {sent > 0 ? (
        <span className="badge badge-success">أُرسل له {number(sent)}</span>
      ) : (
        (ads ?? 0) + owners + brokers > 0 && <span className="text-xs text-slate-500">لم يُرسل له شيء بعد</span>
      )}
      {(request.has_staff_notes ?? Boolean(request.staff_notes?.trim())) && (
        <span className="badge badge-gold-soft" title={request.staff_notes || undefined}>
          عليه ملاحظات
        </span>
      )}
    </div>
  );
}
