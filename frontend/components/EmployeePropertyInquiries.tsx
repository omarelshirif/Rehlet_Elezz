import Link from "next/link";
import CustomerLink from "@/components/CustomerLink";
import EmployeePhoneLinks from "@/components/EmployeePhoneLinks";
import InquiryStatusSelect from "@/components/InquiryStatusSelect";
import { formatDate } from "@/components/SourceDate";
import type { PropertyInquiry } from "@/lib/types";

interface Props {
  propertyId: number;
  /** Newest first; absent when the API answering doesn't send them with the listing. */
  inquiries?: PropertyInquiry[];
  count?: number;
}

/** What visitors asked about this listing, on the listing's own page: who to call back is
 * seen where the listing is, not only in the inbox of every listing's inquiries. */
export default function EmployeePropertyInquiries({ propertyId, inquiries, count }: Props) {
  const total = inquiries?.length ?? count ?? 0;
  if (total === 0) return null;
  const inboxHref = `/employee/inquiries?property=${propertyId}`;

  return (
    <section aria-labelledby="property-inquiries" className="mt-10">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
        <h2 id="property-inquiries" className="text-xl font-bold text-navy">
          استفسارات الزوار عن هذا العقار ({total.toLocaleString("en-US")})
        </h2>
        <Link href={inboxHref} className="text-sm font-medium text-navy underline">
          فتحها في صفحة الاستفسارات
        </Link>
      </div>

      {inquiries && (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="table-head">
                <th className="p-4">العميل</th>
                <th className="p-4">الرسالة</th>
                <th className="p-4">التاريخ</th>
                <th className="p-4">الحالة</th>
              </tr>
            </thead>
            <tbody>
              {inquiries.map((inquiry) => (
                <tr key={inquiry.id} className="border-t border-line align-top">
                  <td className="p-4 font-medium text-slate-800">
                    <CustomerLink customer={{ id: inquiry.customer, name: inquiry.customer_name }} />
                    {inquiry.customer_phone && (
                      <div className="text-xs font-normal text-slate-500">
                        <EmployeePhoneLinks phone={inquiry.customer_phone} />
                      </div>
                    )}
                  </td>
                  <td className="max-w-md p-4 whitespace-pre-line text-slate-700">{inquiry.message || "—"}</td>
                  <td className="p-4 whitespace-nowrap text-slate-500">
                    <time dateTime={inquiry.created_at}>{formatDate(inquiry.created_at)}</time>
                  </td>
                  <td className="p-4">
                    <InquiryStatusSelect inquiryId={inquiry.id} initialStatus={inquiry.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
