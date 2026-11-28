"use client";

import { useState } from "react";
import Image from "next/image";
import EmployeeFilePicker from "@/components/EmployeeFilePicker";
import type { StaffPropertyImage } from "@/lib/types";

interface Props {
  propertyId: number;
  initialImages: StaffPropertyImage[];
}

function isStaffImage(data: unknown): data is StaffPropertyImage {
  return typeof data === "object" && data !== null && "id" in data && "clean_status" in data;
}

// DRF reports errors per field, e.g. {images: ["..."]}.
function firstError(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  const value = Object.values(data)[0];
  return Array.isArray(value) && typeof value[0] === "string" ? value[0] : null;
}

export default function PropertyImagesEditor({ propertyId, initialImages }: Props) {
  const [images, setImages] = useState(initialImages);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const endpoint = `/api/employee/properties/${propertyId}/images`;

  const add = async (files: File[]) => {
    if (files.length === 0) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    files.forEach((file) => form.append("images", file));
    try {
      const res = await fetch(endpoint, { method: "POST", body: form });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        setError(firstError(data) || "تعذر رفع الصور");
        return;
      }
      setImages(data as StaffPropertyImage[]);
    } catch {
      setError("تعذر الاتصال بالخادم");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (imageId: number) => {
    if (!window.confirm("حذف هذه الصورة نهائيًا؟")) return;
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`${endpoint}/${imageId}`, { method: "DELETE" });
      if (!res.ok) throw new Error(`status ${res.status}`);
      setImages((prev) => prev.filter((image) => image.id !== imageId));
    } catch {
      setError("تعذر حذف الصورة");
    } finally {
      setBusy(false);
    }
  };

  const restoreOriginal = async (imageId: number) => {
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`${endpoint}/${imageId}`, { method: "PATCH" });
      const data: unknown = await res.json().catch(() => null);
      if (!res.ok || !isStaffImage(data)) throw new Error(`status ${res.status}`);
      setImages((prev) => prev.map((image) => (image.id === imageId ? data : image)));
    } catch {
      setError("تعذر الرجوع للصورة الأصلية");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card p-6 mt-6">
      <h2 className="font-bold text-lg text-navy mb-3">صور العقار ({images.length})</h2>
      {images.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
          {images.map((image) => (
            <div key={image.id} className="relative aspect-[4/3] bg-slate-200 rounded-lg overflow-hidden">
              <Image
                src={image.url}
                alt=""
                fill
                sizes="200px"
                className={`object-cover ${image.clean_status === "ad" ? "opacity-40" : ""}`}
              />
              {(image.clean_status === "cleaned" || image.clean_status === "ad") && (
                <div className="absolute bottom-0 inset-x-0 bg-white/90 p-1.5 flex flex-wrap items-center gap-1.5">
                  <span className={`badge ${image.clean_status === "ad" ? "badge-danger" : "badge-success"}`}>
                    {image.clean_status === "ad" ? "مخفية: إعلان" : "أزيلت بيانات المعلن"}
                  </span>
                  <a
                    href={image.original_url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-xs font-medium text-navy underline"
                  >
                    الأصل
                  </a>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => restoreOriginal(image.id)}
                    className="btn btn-outline btn-sm px-2 py-1 text-xs"
                  >
                    {image.clean_status === "ad" ? "أظهرها" : "استخدم الأصل"}
                  </button>
                </div>
              )}
              <button
                type="button"
                disabled={busy}
                onClick={() => remove(image.id)}
                className="absolute top-2 end-2 bg-red-600 text-white text-xs font-medium rounded-lg px-2 py-1 disabled:opacity-50"
              >
                حذف
              </button>
            </div>
          ))}
        </div>
      )}
      <label htmlFor="add-images" className="block text-sm font-medium text-slate-600 mb-1">
        إضافة صور
      </label>
      <EmployeeFilePicker
        id="add-images"
        accept="image/jpeg,image/png,image/webp"
        buttonLabel="اختيار الصور"
        note={busy ? "جارِ الرفع…" : "تُرفع فور اختيارها"}
        disabled={busy}
        onPick={(files) => void add(files)}
      />
      <p className="text-xs text-slate-500 font-normal mt-1">
        حتى 20 صورة، وبحد أقصى 10 ميجا للصورة (JPG أو PNG أو WEBP)
      </p>
      {error && (
        <p role="alert" className="text-red-600 text-sm font-medium mt-2">
          {error}
        </p>
      )}
    </section>
  );
}
