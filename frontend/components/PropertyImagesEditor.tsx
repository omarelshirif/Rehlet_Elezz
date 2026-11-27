"use client";

import { useState } from "react";
import Image from "next/image";
import type { PropertyImage } from "@/lib/types";

interface Props {
  propertyId: number;
  initialImages: PropertyImage[];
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

  const add = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    Array.from(files).forEach((file) => form.append("images", file));
    try {
      const res = await fetch(endpoint, { method: "POST", body: form });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        setError(firstError(data) || "تعذر رفع الصور");
        return;
      }
      setImages(data as PropertyImage[]);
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

  return (
    <section className="bg-white rounded-xl shadow-sm border border-line p-6 mt-6">
      <h2 className="font-bold text-lg text-navy mb-3">صور العقار ({images.length})</h2>
      {images.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
          {images.map((image) => (
            <div key={image.id} className="relative aspect-[4/3] bg-slate-200 rounded-lg overflow-hidden">
              <Image src={image.url} alt="" fill sizes="200px" className="object-cover" />
              <button
                type="button"
                disabled={busy}
                onClick={() => remove(image.id)}
                className="absolute top-2 left-2 bg-red-600 text-white text-xs font-medium rounded-lg px-2 py-1 disabled:opacity-50"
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
      <input
        id="add-images"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        disabled={busy}
        onChange={(e) => {
          void add(e.target.files);
          e.target.value = "";
        }}
        className="w-full border border-line rounded-lg px-3 py-2"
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
