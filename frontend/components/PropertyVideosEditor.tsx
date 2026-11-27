"use client";

import { useState } from "react";
import type { PropertyVideo } from "@/lib/types";

// DRF reports errors per field, e.g. {videos: ["..."]}.
function firstError(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  const value = Object.values(data)[0];
  return Array.isArray(value) && typeof value[0] === "string" ? value[0] : null;
}

export default function PropertyVideosEditor({
  propertyId,
  initialVideos,
}: {
  propertyId: number;
  initialVideos: PropertyVideo[];
}) {
  const [videos, setVideos] = useState(initialVideos);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const endpoint = `/api/employee/properties/${propertyId}/videos`;

  const add = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    Array.from(files).forEach((file) => form.append("videos", file));
    try {
      const res = await fetch(endpoint, { method: "POST", body: form });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        setError(firstError(data) || "تعذر رفع الفيديو");
        return;
      }
      setVideos(data as PropertyVideo[]);
    } catch {
      setError("تعذر الاتصال بالخادم");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (videoId: number) => {
    if (!window.confirm("حذف هذا الفيديو نهائيًا؟")) return;
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`${endpoint}/${videoId}`, { method: "DELETE" });
      if (!res.ok) throw new Error(`status ${res.status}`);
      setVideos((prev) => prev.filter((video) => video.id !== videoId));
    } catch {
      setError("تعذر حذف الفيديو");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="bg-white rounded-xl shadow-sm border border-line p-6 mt-6">
      <h2 className="font-bold text-lg text-navy mb-3">فيديوهات العقار ({videos.length})</h2>
      {videos.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
          {videos.map((video) => (
            <div key={video.id} className="relative bg-slate-900 rounded-lg overflow-hidden">
              <video src={video.url} controls preload="metadata" className="w-full aspect-video" />
              <button
                type="button"
                disabled={busy}
                onClick={() => remove(video.id)}
                className="absolute top-2 left-2 bg-red-600 text-white text-xs font-medium rounded-lg px-2 py-1 disabled:opacity-50"
              >
                حذف
              </button>
            </div>
          ))}
        </div>
      )}
      <label htmlFor="add-videos" className="block text-sm font-medium text-slate-600 mb-1">
        إضافة فيديو
      </label>
      <input
        id="add-videos"
        type="file"
        accept="video/mp4,video/quicktime,video/webm,video/3gpp,.mp4,.mov,.m4v,.3gp,.webm"
        multiple
        disabled={busy}
        onChange={(e) => {
          void add(e.target.files);
          e.target.value = "";
        }}
        className="w-full border border-line rounded-lg px-3 py-2"
      />
      <p className="text-xs text-slate-500 font-normal mt-1">
        {busy ? "جارٍ الرفع…" : "حتى 5 فيديوهات، وبحد أقصى 100 ميجا للفيديو (MP4 أو MOV)"}
      </p>
      {error && (
        <p role="alert" className="text-red-600 text-sm font-medium mt-2">
          {error}
        </p>
      )}
    </section>
  );
}
