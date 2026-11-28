import type { Metadata } from "next";
import { apiGet } from "@/lib/api";
import { PROPERTY_TYPE_CHOICES, type RequestFormOptions } from "@/lib/types";
import RequestForm from "./RequestForm";

export const metadata: Metadata = { title: "اطلب عقارك" };
export const dynamic = "force-dynamic";

// When our own lists can't be read, the form still opens with the ten general kinds.
const FALLBACK_OPTIONS: RequestFormOptions = {
  property_types: [...PROPERTY_TYPE_CHOICES],
  cities: [{ name: "الرياض", region: "منطقة الرياض" }],
  regions: ["منطقة الرياض"],
  districts: {},
};

export default async function PropertyRequestPage() {
  // Read here, before the form is drawn. Read by the browser after it, the lists arrived late
  // and replaced a kind of property the visitor had already chosen.
  const options = await apiGet<RequestFormOptions>("/property-requests/options/")
    .then((found) => (found.property_types.length > 0 ? found : FALLBACK_OPTIONS))
    .catch(() => FALLBACK_OPTIONS);

  return <RequestForm options={options} />;
}
