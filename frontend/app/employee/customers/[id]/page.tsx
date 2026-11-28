import { cache } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { employeeFetch, ApiServerError } from "@/lib/api-server";
import type { CustomerFile } from "@/lib/types";
import { INQUIRY_STATUS_LABELS } from "@/lib/types";
import CustomerIdentityBadge from "@/components/CustomerIdentity";
import CustomerNameEditor from "@/components/CustomerNameEditor";
import CustomerPhoneEditor from "@/components/CustomerPhoneEditor";
import { phoneSourceOf } from "@/lib/phone-source";
import { Empty, Fact, phoneOriginText, Section } from "@/components/CustomerFileParts";
import CustomerRequestsTable from "@/components/CustomerRequestsTable";
import PropertyPrice from "@/components/PropertyPrice";
import SourceDate, { formatDate } from "@/components/SourceDate";

export const dynamic = "force-dynamic";

// A broker's file can hold thousands of rows: each section opens on its first ones.
const ROWS_AT_FIRST = 50;

// Asked once per page view, though both the tab's title and the page read it.
const loadCustomer = cache((id: string) => employeeFetch<CustomerFile>(`/employee/customers/${id}/`));

type PageProps = { params: Promise<{ id: string }>; searchParams: Promise<{ all?: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { id } = await params;
  try {
    return { title: /^\d+$/.test(id) ? (await loadCustomer(id)).name || "عميل" : "عميل" };
  } catch {
    // The page itself answers a missing customer or an ended session.
    return { title: "عميل" };
  }
}

export default async function CustomerPage({ params, searchParams }: PageProps) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const limit = (await searchParams).all === "1" ? Infinity : ROWS_AT_FIRST;
  const allHref = `/employee/customers/${id}?all=1`;

  let customer: CustomerFile;
  try {
    customer = await loadCustomer(id);
  } catch (err) {
    if (err instanceof ApiServerError && err.status === 404) notFound();
    throw err;
  }

  const { counts } = customer;
  const digits = customer.phone?.replace(/\D/g, "");
  // Customers synced from Haraj carry its prefix; any other source id is DealApp's.
  const sourceName = customer.external_id?.startsWith("haraj-") ? "حراج" : "ديل أب";
  // A DealApp or Haraj request of theirs that is still open, to ask its source for the number from here.
  const pullFrom = customer.phone
    ? undefined
    : customer.requests.find((req) => req.is_active && !req.hidden_by_staff && phoneSourceOf(req.link));
  const requestTitles = new Map(
    customer.requests.map((req) => [req.id, req.title || `${req.property_type} ${req.purpose}`.trim()])
  );
  const properties = [
    ...customer.offered_properties.map((property) => ({ property, role: "عرضه كمالك" })),
    ...customer.purchased_properties.map((property) => ({ property, role: "اشتراه / استأجره" })),
  ];
  const requests = customer.requests.slice(0, limit);
  const shownProperties = properties.slice(0, limit);
  const sentMatches = customer.sent_matches.slice(0, limit);
  const inquiries = customer.inquiries.slice(0, limit);
  const stats = [
    { label: "كل الطلبات", value: counts.requests },
    { label: "طلبات سارية", value: counts.active_requests },
    { label: "توافقات متاحة الآن", value: counts.open_matches },
    { label: "عقارات أُرسلت له", value: counts.sent_matches },
    { label: "عروضه (عقاراته)", value: counts.offered_properties + counts.purchased_properties },
    { label: "استفساراته", value: counts.inquiries },
  ];

  return (
    <div className="container mx-auto px-4 py-10">
      <Link href="/employee/customers" className="text-sm font-medium text-navy underline">
        رجوع لكل العملاء
      </Link>

      <div className="card mt-3 mb-6 p-6">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <h1 className="page-title mb-2">
              <CustomerNameEditor key={customer.name} customerId={customer.id} initialName={customer.name} />
            </h1>
            <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
              <span className="bg-slate-100 rounded-full px-3 py-1">{customer.customer_type_label}</span>
              <CustomerIdentityBadge identity={customer.identity} />
              <span className="bg-slate-100 rounded-full px-3 py-1">
                {customer.external_id ? `من ${sourceName}` : "عميل مباشر"}
              </span>
            </div>
          </div>
          {customer.phone && digits && (
            <div className="flex gap-2 flex-wrap">
              <a
                href={`tel:${customer.phone}`}
                className="btn btn-primary"
              >
                اتصال
              </a>
              <a
                href={`https://wa.me/${digits}`}
                target="_blank"
                rel="noopener noreferrer"
                className="bg-emerald-600 text-white rounded-lg px-5 py-2 font-bold hover:bg-emerald-700 transition"
              >
                واتساب
              </a>
            </div>
          )}
        </div>

        <dl className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-5 mt-6 text-sm">
          <Fact label="الجوال (هوية العميل)">
            <CustomerPhoneEditor
              key={customer.phone ?? "none"}
              customerId={customer.id}
              initialPhone={customer.phone}
              pullFromRequestId={pullFrom?.id}
              pullSource={phoneSourceOf(pullFrom?.link)}
            />
          </Fact>
          <Fact label="متى وصل الرقم">{phoneOriginText(customer, sourceName)}</Fact>
          {customer.same_as && (
            <Fact label="الشخص نفسه بحساب آخر">
              <Link href={`/employee/customers/${customer.same_as.id}`} className="text-navy underline" dir="auto">
                {customer.same_as.name}
              </Link>
              <span className="block text-xs font-normal text-slate-500">الرقم المعروض هنا مسجل في ذلك الملف</span>
            </Fact>
          )}
          <Fact label="البريد الإلكتروني">{customer.email || "—"}</Fact>
          <Fact label="أُضيف للمنصة">{customer.created_at ? formatDate(customer.created_at) : "قبل بدء التسجيل"}</Fact>
          <Fact label="آخر نشاط">{customer.last_activity_at ? formatDate(customer.last_activity_at) : "—"}</Fact>
          <Fact label="الموظف المسؤول">
            {customer.staff_names.length > 0 ? customer.staff_names.join("، ") : "لم يُحدد"}
          </Fact>
        </dl>

        {customer.other_names.length > 0 && (
          <div className="mt-6 rounded-lg bg-gold/10 px-4 py-3 text-sm">
            <p className="font-bold text-gold-deep mb-2">أسماء أخرى ظهر بها نفس الرقم</p>
            <ul className="flex flex-col gap-1">
              {customer.other_names.map((other) => (
                <li key={other.id} className="text-slate-700">
                  <span className="font-bold">{other.name}</span>
                  <span className="font-normal text-slate-500">
                    {" · "}
                    {other.source_label || "مصدر غير معروف"}
                    {" · "}
                    {other.first_seen_at.slice(0, 10) === other.last_seen_at.slice(0, 10)
                      ? formatDate(other.first_seen_at)
                      : `من ${formatDate(other.first_seen_at)} إلى ${formatDate(other.last_seen_at)}`}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 mb-8">
        {stats.map((stat) => (
          <div key={stat.label} className="card p-4 text-center">
            <div className="page-title">{stat.value}</div>
            <div className="text-xs font-medium text-slate-500 mt-1">{stat.label}</div>
          </div>
        ))}
      </div>

      <Section title="الطلبات" count={customer.requests.length} shown={requests.length} allHref={allHref}>
        {requests.length > 0 ? (
          <CustomerRequestsTable requests={requests} backTo={`/employee/customers/${id}`} />
        ) : (
          <Empty text="لا توجد طلبات لهذا العميل" />
        )}
      </Section>

      <Section title="العروض (عقارات العميل)" count={properties.length} shown={shownProperties.length} allHref={allHref}>
        {properties.length > 0 ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="table-head">
                <th className="p-4">العقار</th>
                <th className="p-4">علاقته به</th>
                <th className="p-4">المدينة / الحي</th>
                <th className="p-4">السعر</th>
                <th className="p-4">تاريخ العرض</th>
                <th className="p-4">الحالة</th>
              </tr>
            </thead>
            <tbody>
              {shownProperties.map(({ property, role }) => (
                <tr key={`${role}-${property.id}`} className="border-t border-line">
                  <td className="p-4">
                    <Link href={`/employee/properties/${property.id}`} className="text-navy font-medium underline">
                      {property.title || property.property_type || `عقار رقم ${property.id}`}
                    </Link>
                  </td>
                  <td className="p-4">{role}</td>
                  <td className="p-4">{[property.district, property.city].filter(Boolean).join(" - ")}</td>
                  <td className="p-4 font-medium">
                    <PropertyPrice price={property.price_display} period={property.price_period} />
                  </td>
                  <td className="p-4">
                    <SourceDate date={property.listed_at} addedAt={property.created_at} />
                  </td>
                  <td className="p-4">
                    {property.is_active === false ? (
                      <span className="text-red-600 font-medium">انتهى</span>
                    ) : (
                      <span className="text-emerald-700 font-medium">ساري</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Empty text="لم يعرض هذا العميل عقارات" />
        )}
      </Section>

      <Section
        title="ما أُرسل له من عقارات"
        count={customer.sent_matches.length}
        shown={sentMatches.length}
        allHref={allHref}
      >
        {customer.sent_matches.length > 0 ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="table-head">
                <th className="p-4">العقار</th>
                <th className="p-4">للطلب</th>
                <th className="p-4">التوافق</th>
                <th className="p-4">تاريخ الإرسال</th>
                <th className="p-4">أرسله</th>
              </tr>
            </thead>
            <tbody>
              {sentMatches.map((match) => (
                <tr key={match.id} className="border-t border-line">
                  <td className="p-4">
                    <Link href={`/employee/properties/${match.property}`} className="text-navy font-medium underline">
                      {match.property_title || `عقار رقم ${match.property}`}
                    </Link>
                    <div className="text-xs text-slate-500 font-normal">
                      {[match.property_district, match.property_price].filter(Boolean).join(" · ")}
                    </div>
                  </td>
                  <td className="p-4">
                    <Link href={`/employee/matches/${match.request}`} className="text-navy font-medium underline">
                      {requestTitles.get(match.request) || `طلب رقم ${match.request}`}
                    </Link>
                  </td>
                  <td className="p-4 font-medium">{Math.round(match.match_score)}%</td>
                  <td className="p-4">{match.sent_at ? formatDate(match.sent_at) : "قبل بدء التسجيل"}</td>
                  <td className="p-4">{match.sent_by_name || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Empty text="لم يُرسل له أي عقار بعد" />
        )}
      </Section>

      <Section title="الاستفسارات" count={customer.inquiries.length} shown={inquiries.length} allHref={allHref}>
        {customer.inquiries.length > 0 ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="table-head">
                <th className="p-4">العقار</th>
                <th className="p-4">الرسالة</th>
                <th className="p-4">التاريخ</th>
                <th className="p-4">الحالة</th>
              </tr>
            </thead>
            <tbody>
              {inquiries.map((inquiry) => (
                <tr key={inquiry.id} className="border-t border-line align-top">
                  <td className="p-4">
                    <Link href={`/employee/properties/${inquiry.property}`} className="text-navy font-medium underline">
                      {inquiry.property_title || `عقار رقم ${inquiry.property}`}
                    </Link>
                  </td>
                  <td className="p-4 whitespace-pre-line font-normal text-slate-700">{inquiry.message || "—"}</td>
                  <td className="p-4">{formatDate(inquiry.created_at)}</td>
                  <td className="p-4">{INQUIRY_STATUS_LABELS[inquiry.status] ?? inquiry.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Empty text="لا توجد استفسارات من هذا العميل" />
        )}
      </Section>
    </div>
  );
}
