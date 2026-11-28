"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { PhoneSource } from "@/lib/phone-source";

/** The customer a typed number already belongs to, as Django names them when it refuses it. */
interface OtherCustomer {
  id: number;
  name: string;
}

function otherCustomerIn(data: unknown): OtherCustomer | null {
  if (typeof data !== "object" || data === null || !("other_customer" in data)) return null;
  const other = data.other_customer;
  if (typeof other !== "object" || other === null || !("id" in other) || !("name" in other)) return null;
  return typeof other.id === "number" && typeof other.name === "string" ? { id: other.id, name: other.name } : null;
}

// What joining two customers does (listings/customers.py: claim_phone, merge_customers), said
// before it is done: it cannot be taken back.
const mergeQuestion = (name: string) =>
  `الرقم مسجل للعميل «${name}»، فالاثنان شخص واحد. الدمج يضم هذا العميل إلى ملف «${name}»: تنتقل إليه طلباته وعقاراته واستفساراته، ويُحفظ اسمه ضمن «أسماء أخرى» في الملف، ولا يبقى له ملف مستقل. وإن كان الاثنان مسحوبين من مصدرين مختلفين يبقى الملفان ويُربطان بالرقم نفسه. لا يمكن التراجع عن الدمج. هل تريد المتابعة؟`;

interface Props {
  customerId: number;
  initialPhone: string | null;
  /** A DealApp or Haraj request of this customer; offers to ask its source for the number while there is none. */
  pullFromRequestId?: number;
  /** Where that request came from, for the button's words. */
  pullSource?: PhoneSource;
}

/** DealApp and Haraj hide customer numbers, so an employee can ask the source for one or type it in here. */
export default function CustomerPhoneEditor({ customerId, initialPhone, pullFromRequestId, pullSource = "dealapp" }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [phone, setPhone] = useState(initialPhone);
  const [draft, setDraft] = useState(initialPhone ?? "");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  // The typed number is another customer's: who, so the two can be joined.
  const [holder, setHolder] = useState<OtherCustomer | null>(null);

  const save = async (merge: boolean) => {
    setSaving(true);
    setError("");
    try {
      const res = await fetch(`/api/employee/customers/${customerId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(merge ? { phone: draft, merge: true } : { phone: draft }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        const other = otherCustomerIn(data);
        setHolder(other);
        // Named with a link below; any other refusal is said as Django words it.
        setError(other ? "" : data?.phone?.[0] || data?.detail || "تعذر حفظ الرقم");
        return;
      }
      setHolder(null);
      setPhone(data.phone);
      setDraft(data.phone ?? "");
      setEditing(false);
      // After a merge the customer who is left is usually the other one: this one's own page
      // no longer exists. Anywhere else the page is read again, since its WhatsApp buttons
      // depend on the number.
      if (data.id !== customerId && pathname === `/employee/customers/${customerId}`) {
        router.replace(`/employee/customers/${data.id}`);
      } else {
        router.refresh();
      }
    } catch {
      setError("تعذر الاتصال بالخادم");
    } finally {
      setSaving(false);
    }
  };

  const merge = () => {
    if (holder && window.confirm(mergeQuestion(holder.name))) void save(true);
  };

  // The source records this as the account contacting the customer, so it is one press per request.
  const pull = async () => {
    setSaving(true);
    setError("");
    try {
      const res = await fetch(`/api/employee/requests/${pullFromRequestId}/pull-phone`, { method: "POST" });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.phone) {
        setError(data?.detail || "تعذر سحب الرقم");
        return;
      }
      setPhone(data.phone);
      setDraft(data.phone);
      router.refresh();
    } catch {
      setError("تعذر الاتصال بالخادم");
    } finally {
      setSaving(false);
    }
  };

  if (!editing) {
    return (
      <span className="inline-flex flex-col gap-1">
        <span className="inline-flex items-center gap-2">
          <span dir="ltr">{phone || "الرقم غير متاح"}</span>
          {!phone && pullFromRequestId !== undefined && (
            <button
              type="button"
              onClick={pull}
              disabled={saving}
              className="text-xs font-bold text-navy underline disabled:opacity-50"
            >
              {saving ? "جاري السحب..." : pullSource === "haraj" ? "اسحب الرقم من حراج" : "اسحب الرقم من ديل أب"}
            </button>
          )}
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="text-xs font-medium text-navy underline"
          >
            {phone ? "تعديل" : "إضافة رقم"}
          </button>
        </span>
        {error && <span className="text-red-600 text-xs font-medium">{error}</span>}
      </span>
    );
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void save(false);
      }}
      className="inline-flex flex-col gap-1"
    >
      <span className="inline-flex items-center gap-2">
        <input
          type="tel"
          dir="ltr"
          value={draft}
          onChange={(e) => {
            setDraft(e.target.value);
            // The offer to merge was about the number as it was typed.
            setHolder(null);
          }}
          placeholder="05XXXXXXXX"
          className="border border-line rounded-lg px-2 py-1 w-36"
        />
        <button type="submit" disabled={saving} className="text-xs font-bold text-navy underline disabled:opacity-50">
          حفظ
        </button>
        <button
          type="button"
          onClick={() => {
            setEditing(false);
            setHolder(null);
          }}
          className="text-xs font-medium text-slate-500"
        >
          إلغاء
        </button>
      </span>
      {holder && (
        <span role="alert" className="flex max-w-xs flex-wrap items-center gap-x-2 gap-y-1 text-xs font-medium text-red-600">
          هذا الرقم مسجل لعميل آخر:
          <Link href={`/employee/customers/${holder.id}`} target="_blank" className="text-navy underline" dir="auto">
            {holder.name}
          </Link>
          <button type="button" onClick={merge} disabled={saving} className="font-bold text-navy underline disabled:opacity-50">
            دمج العميلين
          </button>
        </span>
      )}
      {error && <span className="text-red-600 text-xs font-medium">{error}</span>}
    </form>
  );
}
