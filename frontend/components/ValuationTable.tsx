import type { ValuationDistrict, ValuationReferenceData } from "@/lib/types";

const number = (value: number): string => Math.round(value).toLocaleString("en-US");

/** Which reference the table shows: the Authority's deals or the platform's own listings. */
export type ValuationView = "deals" | "asking";

interface Cell {
  average: number;
  count: number;
  enough: boolean;
}

function cellOf(row: ValuationDistrict, unitType: string, view: ValuationView): Cell | null {
  if (view === "deals") {
    const figure = row.figures[unitType];
    return figure ? { average: figure.average, count: figure.deals, enough: figure.enough } : null;
  }
  const figure = row.asking[unitType];
  return figure ? { average: figure.average, count: figure.listings, enough: figure.enough } : null;
}

interface Props {
  rows: readonly ValuationDistrict[];
  kinds: ValuationReferenceData["kinds"];
  view: ValuationView;
  onChoose: (row: ValuationDistrict) => void;
  /** What an average is counted over, in words; "صفقة" or "إعلان" by the view when left out. */
  counted?: string;
}

/** Every district's average price per metre by kind of unit, from one reference. */
export default function ValuationTable({ rows, kinds, view, onChoose, counted: named }: Props) {
  const counted = named ?? (view === "deals" ? "صفقة" : "إعلان");
  const weak = "العدد قليل، المتوسط ضعيف الدلالة";
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="table-head">
            <th className="p-3">الحي</th>
            {kinds.map((kind) => (
              <th key={kind.unit_type} className="whitespace-nowrap p-3">
                {kind.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.city}/${row.district}`} className="border-t border-line">
              <td className="p-3">
                <button
                  type="button"
                  onClick={() => onChoose(row)}
                  className="whitespace-nowrap font-medium text-navy underline-offset-4 hover:underline"
                >
                  {row.district}
                </button>
              </td>
              {kinds.map((kind) => {
                const cell = cellOf(row, kind.unit_type, view);
                return (
                  <td key={kind.unit_type} className="whitespace-nowrap p-3">
                    {cell ? (
                      <span className={cell.enough ? "text-slate-800" : "text-slate-500"} title={cell.enough ? undefined : weak}>
                        <span dir="ltr" className="font-medium">
                          {number(cell.average)}
                        </span>
                        <span className="block text-xs text-slate-500">
                          <span dir="ltr">{number(cell.count)}</span> {counted}
                        </span>
                      </span>
                    ) : (
                      <span className="text-slate-300">—</span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
          {rows.length === 0 && (
            <tr className="border-t border-line">
              <td colSpan={kinds.length + 1} className="p-6 text-center text-slate-500">
                لا يوجد حي بهذا الاسم في هذا المرجع.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
