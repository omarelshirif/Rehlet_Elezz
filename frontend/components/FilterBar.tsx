import Link from "next/link";

export default function FilterBar({
  source,
  q,
  purpose,
  minPrice,
  maxPrice,
}: {
  source: string;
  q: string;
  purpose: string;
  minPrice: string;
  maxPrice: string;
}) {
  return (
    <form
      method="get"
      className="bg-white rounded-2xl shadow-md border border-slate-100 p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end"
    >
      <div className="md:col-span-2">
        <label className="block text-xs font-bold text-slate-500 mb-1">
          بحث
        </label>
        <input
          type="text"
          name="q"
          defaultValue={q}
          placeholder="ابحث عن عقار..."
          className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
        />
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-500 mb-1">
          المصدر
        </label>
        <select
          name="source"
          defaultValue={source}
          className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
        >
          <option value="agency">عقارات الوكالة</option>
          <option value="customers">عقارات العملاء</option>
        </select>
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-500 mb-1">
          الغرض
        </label>
        <select
          name="purpose"
          defaultValue={purpose}
          className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
        >
          <option value="">الكل</option>
          <option value="للبيع">للبيع</option>
          <option value="للإيجار">للإيجار</option>
        </select>
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-500 mb-1">
          أقل سعر
        </label>
        <input
          type="number"
          name="min_price"
          defaultValue={minPrice}
          min={0}
          className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
        />
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-500 mb-1">
          أعلى سعر
        </label>
        <input
          type="number"
          name="max_price"
          defaultValue={maxPrice}
          min={0}
          className="w-full border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-gold"
        />
      </div>

      <div className="md:col-span-6 flex justify-end gap-3">
        <Link
          href="/"
          className="px-5 py-2 rounded-xl font-bold text-slate-500 hover:text-slate-700 transition"
        >
          مسح الفلاتر
        </Link>
        <button
          type="submit"
          className="px-6 py-2 rounded-xl font-black bg-navy text-white hover:bg-slate-800 transition"
        >
          بحث
        </button>
      </div>
    </form>
  );
}
