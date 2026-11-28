import Link from "next/link";
import type { EmployeeAlerts } from "@/lib/api-server";
import type { DashboardStats } from "@/lib/types";

interface Props {
  stats: DashboardStats;
  alerts: EmployeeAlerts;
}

interface NewItem {
  label: string;
  count: number;
  href: string;
}

const number = (value: number) => value.toLocaleString("en-US");
// What every "waiting" count is a count of: customers who can be reached, nothing sent yet.
const WAITING = "phone=yes&sent=no";

const DAY = new Intl.DateTimeFormat("ar-EG-u-nu-latn", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

/** "2026-11-26" as a spoken date. Noon keeps the day from slipping in any time zone. */
function longDate(isoDay: string): string {
  const date = new Date(`${isoDay}T12:00:00`);
  return Number.isNaN(date.getTime()) ? isoDay : DAY.format(date);
}

/** The day before "2026-11-26", for a list's "from this date" filter: the last 24 hours reach into it. */
function dayBefore(isoDay: string): string | undefined {
  const date = new Date(`${isoDay}T12:00:00Z`);
  if (Number.isNaN(date.getTime())) return undefined;
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

function NewGroup({ title, items }: { title: string; items: readonly NewItem[] }) {
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-sm font-medium text-slate-500">{title}</h3>
      <ul>
        {items.map((item) => (
          <li key={item.href} className="border-t border-line first:border-t-0">
            <Link
              href={item.href}
              className="group flex items-center justify-between gap-3 py-2.5 text-navy transition hover:text-gold-deep"
            >
              <span className={item.count > 0 ? "font-medium" : "text-slate-500"}>{item.label}</span>
              <span
                className={`min-w-9 rounded-full px-2.5 py-0.5 text-center text-sm font-bold tabular-nums ${
                  item.count > 0 ? "bg-gold text-navy" : "bg-slate-100 text-slate-500"
                }`}
              >
                {number(item.count)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Total({ label, value, note, href }: { label: string; value: number; note: string; href: string }) {
  return (
    <li className="border-t border-line first:border-t-0">
      <Link href={href} className="flex items-baseline justify-between gap-3 py-3 transition hover:text-gold-deep">
        <span>
          <span className="block font-medium text-navy">{label}</span>
          <span className="block text-sm text-slate-500">{note}</span>
        </span>
        <span className="page-title tabular-nums">{number(value)}</span>
      </Link>
    </li>
  );
}

export default function EmployeeDashboard({ stats, alerts }: Props) {
  // The lists open on what is new: filtered from yesterday where a list has a date filter.
  // The match lists have none for the match's own date, so they open whole, new ones marked.
  const since = dayBefore(stats.today);
  const recent = since ? `date_from=${since}` : "";
  const matches: NewItem[] = [
    { label: "مع العقارات", count: alerts.new_matches, href: "/employee/matches" },
    { label: "مع عقارات الملاك", count: alerts.new_owner_matches, href: "/employee/owner-matches" },
    { label: "مع عقارات الوسطاء", count: alerts.new_broker_matches, href: "/employee/broker-matches" },
  ];
  const people: NewItem[] = [
    { label: "طلبات", count: alerts.new_requests, href: `/employee/requests?${recent}` },
    { label: "عملاء", count: alerts.new_customers, href: `/employee/customers?${recent}` },
  ];
  const listings: NewItem[] = [
    { label: "عقارات", count: alerts.new_properties, href: `/employee/properties?${recent}` },
    { label: "عقارات ملاك", count: alerts.new_owner_properties, href: `/employee/owner-properties?${recent}` },
    { label: "عقارات وسطاء", count: alerts.new_broker_properties, href: `/employee/broker-properties?${recent}` },
  ];

  // Work to do. Each number is the count of the list its row opens: requests of customers
  // who have a number and were sent nothing yet, and inquiries nobody answered.
  const mine: NewItem[] = [
    { label: "طلبات مسندة لي", count: alerts.my_waiting_requests ?? 0, href: `/employee/matches?${WAITING}&assigned=me` },
    {
      label: "استفسارات تنتظر الرد",
      count: alerts.waiting_inquiries ?? alerts.new_inquiries,
      href: "/employee/inquiries?status=new",
    },
  ];
  const waiting: NewItem[] = [
    { label: "لها عقارات مناسبة", count: alerts.waiting_requests ?? 0, href: `/employee/matches?${WAITING}` },
    { label: "لها عقارات ملاك", count: alerts.waiting_owner_requests ?? 0, href: `/employee/owner-matches?${WAITING}` },
    { label: "لها عقارات وسطاء", count: alerts.waiting_broker_requests ?? 0, href: `/employee/broker-matches?${WAITING}` },
  ];

  // The three kinds as the dashboard counts them: customers' listings still up at their source.
  const kinds = [
    { label: "العقارات", value: stats.listings_by_kind.ad, href: "/employee/properties?type=customer&active=yes" },
    { label: "عقارات الملاك", value: stats.listings_by_kind.owner, href: "/employee/owner-properties?active=yes" },
    { label: "عقارات الوسطاء", value: stats.listings_by_kind.broker, href: "/employee/broker-properties?active=yes" },
  ];
  // The staff tab lists every listing of ours; visitors see the ones that are up and worth showing.
  const ours = stats.agency_listings_count ?? stats.agency_properties_count;
  const largest = Math.max(1, ...kinds.map((kind) => kind.value));

  const { used, limit } = stats.phone_pulls;
  const pullsLeft = Math.max(0, limit - used);
  const pullShare = limit > 0 ? Math.min(100, (used / limit) * 100) : 0;

  return (
    <div className="container mx-auto px-4 py-10">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">لوحة التحكم</h1>
          <p className="mt-1 text-slate-500">{longDate(stats.today)}</p>
        </div>
        <div className="flex gap-2">
          <Link
            href="/employee/properties/new"
            className="rounded-lg border border-navy px-4 py-2 text-sm font-bold text-navy transition hover:bg-navy hover:text-white"
          >
            إضافة عقار
          </Link>
          <Link
            href="/employee/requests/new"
            className="btn btn-accent btn-sm hover:opacity-90"
          >
            إضافة طلب
          </Link>
        </div>
      </header>

      {alerts.failed_syncs > 0 && (
        <Link
          href="/employee/sync"
          className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-red-200 border-s-4 border-s-red-500 bg-white px-4 py-3 text-sm text-navy transition hover:bg-red-50"
        >
          <span>
            <span className="font-bold text-red-600">تعذّر سحب بعض البيانات.</span> افتح صفحة المزامنة لمعرفة السبب.
          </span>
          <span className="font-medium whitespace-nowrap text-red-600">صفحة المزامنة</span>
        </Link>
      )}

      <section className="card mb-4 p-5" aria-labelledby="waiting-work">
        <h2 id="waiting-work" className="font-sans! text-lg font-bold text-navy">
          بانتظار العمل
        </h2>
        <p className="mb-4 text-sm text-slate-500">
          طلبات عملاء لهم رقم جوال ولم يُرسل لهم أي عقار بعد، واستفسارات لم يُرَد عليها.
        </p>
        <div className="grid grid-cols-1 gap-x-8 gap-y-5 sm:grid-cols-3">
          <NewGroup title="ما ينتظرني" items={mine} />
          <div className="sm:col-span-2">
            <NewGroup title="كل الطلبات التي تنتظر الإرسال" items={waiting} />
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2" aria-labelledby="new-today">
          <h2 id="new-today" className="mb-4 font-sans! text-lg font-bold text-navy">
            الجديد خلال آخر 24 ساعة
          </h2>
          <div className="grid grid-cols-1 gap-x-8 gap-y-5 sm:grid-cols-3">
            <NewGroup title="توافقات" items={matches} />
            <NewGroup title="طلبات وعملاء" items={people} />
            <NewGroup title="عقارات" items={listings} />
          </div>
        </section>

        <section className="flex flex-col justify-between gap-6 rounded-xl bg-navy p-5 text-white" aria-labelledby="all-matches">
          <div>
            <h2 id="all-matches" className="font-sans! text-sm font-medium text-gold">
              التوافقات الذكية
            </h2>
            <p className="mt-2 text-5xl leading-none font-bold tabular-nums">{number(stats.smart_matches_count)}</p>
            <p className="mt-2 text-sm text-slate-300">توافق بين طلبات العملاء والعقارات المعروضة</p>
          </div>
          <Link
            href="/employee/matches"
            className="btn btn-accent btn-sm hover:opacity-90"
          >
            افتح التوافقات
          </Link>
        </section>

        <section className="card p-5 lg:col-span-2" aria-labelledby="listings-shown">
          <div className="mb-4 flex items-baseline justify-between gap-3">
            <h2 id="listings-shown" className="font-sans! text-lg font-bold text-navy">
              عقارات العملاء المعروضة
            </h2>
            <span className="text-sm text-slate-500">
              الإجمالي <span className="font-bold text-navy tabular-nums">{number(stats.customer_properties_count)}</span>
            </span>
          </div>
          <ul className="space-y-4">
            {kinds.map((kind) => (
              <li key={kind.href}>
                <Link href={kind.href} className="group block">
                  <span className="mb-1.5 flex items-baseline justify-between gap-3">
                    <span className="font-medium text-navy transition group-hover:text-gold-deep">{kind.label}</span>
                    <span className="font-bold text-navy tabular-nums">{number(kind.value)}</span>
                  </span>
                  <span className="block h-2 rounded-full bg-slate-100">
                    <span
                      className="block h-2 rounded-full bg-navy transition group-hover:bg-gold-deep"
                      style={{ width: `${kind.value > 0 ? Math.max(1.5, (kind.value / largest) * 100) : 0}%` }}
                    />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>

        <div className="flex flex-col gap-4">
          <section className="card px-5 py-2" aria-label="الإجماليات">
            <ul>
              <Total
                label="الطلبات النشطة"
                value={stats.total_requests_count}
                note={`منها ${number(stats.serious_requests_count)} جادة`}
                href="/employee/requests?active=yes"
              />
              <Total
                label="العملاء"
                value={stats.total_customers_count}
                note={`${number(stats.customers_with_phone_count)} برقم جوال`}
                href="/employee/customers"
              />
              <Total
                label="عقاراتنا"
                value={ours}
                note={
                  stats.agency_listings_count === undefined
                    ? "معروضة على الموقع العام"
                    : `منها ${number(stats.agency_properties_count)} معروضة على الموقع العام`
                }
                href="/employee/properties?type=agency"
              />
            </ul>
          </section>

          <section className="card p-5" aria-labelledby="phone-pulls">
            <div className="flex items-baseline justify-between gap-3">
              <h2 id="phone-pulls" className="font-sans! font-medium text-navy">
                أرقام العملاء من ديل أب
              </h2>
              <span className="text-sm text-slate-500 tabular-nums">
                <span className="text-base font-bold text-navy">{number(used)}</span> من {number(limit)}
              </span>
            </div>
            <div
              className="mt-3 h-2 rounded-full bg-slate-100"
              role="meter"
              aria-valuemin={0}
              aria-valuemax={limit}
              aria-valuenow={Math.min(used, limit)}
              aria-labelledby="phone-pulls"
            >
              <div className={`h-2 rounded-full ${pullsLeft === 0 ? "bg-gold-deep" : "bg-navy"}`} style={{ width: `${pullShare}%` }} />
            </div>
            <p className="mt-2 text-sm text-slate-500">
              {pullsLeft === 0
                ? "اكتمل حد السحب التلقائي لآخر 24 ساعة، والباقي يُسحب لاحقًا."
                : `مرات سؤال ديل أب خلال آخر 24 ساعة، سواء أعطى رقمًا أم لا، والمتاح تلقائيًا ${number(pullsLeft)}.`}
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
