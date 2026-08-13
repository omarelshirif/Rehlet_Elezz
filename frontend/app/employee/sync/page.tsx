"use client";

import { useRef, useState } from "react";

const TASKS = [
  { type: "ads", label: "سحب الإعلانات من ديل أب", hint: "DealApp" },
  { type: "requests", label: "سحب الطلبات من ديل أب", hint: "DealApp" },
  { type: "aqar", label: "سحب الإعلانات من عقار", hint: "Aqar" },
] as const;

export default function SyncPage() {
  const [running, setRunning] = useState<string | null>(null);
  const [log, setLog] = useState("");
  const logRef = useRef<HTMLPreElement>(null);

  const appendLog = (chunk: string) => {
    setLog((prev) => prev + chunk);
    requestAnimationFrame(() => {
      logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
    });
  };

  const runTask = async (taskType: string) => {
    if (running) return;
    setRunning(taskType);
    setLog("");
    appendLog(`>> بدء المهمة: ${taskType}\n`);

    try {
      const res = await fetch(`/api/employee/sync/${taskType}`, {
        method: "POST",
      });

      if (!res.body) {
        const data = await res.json().catch(() => ({}));
        appendLog(`\n[خطأ] ${data.error || "لم يتم استلام رد من الخادم"}\n`);
        setRunning(null);
        return;
      }

      if (!res.ok) {
        const text = await res.text().catch(() => "");
        appendLog(`\n[خطأ ${res.status}] ${text}\n`);
        setRunning(null);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();

      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        appendLog(decoder.decode(value, { stream: true }));
      }

      appendLog("\n>> اكتملت المهمة.\n");
    } catch (err) {
      appendLog(`\n[خطأ] ${err instanceof Error ? err.message : "خطأ غير متوقع"}\n`);
    } finally {
      setRunning(null);
    }
  };

  return (
    <div className="container mx-auto px-4 py-10">
      <div className="mb-6">
        <h1 className="text-3xl font-black text-navy">مزامنة البيانات</h1>
        <p className="text-slate-500 font-medium">
          شغّل مهام المزامنة مع بوابة البيانات الخارجية وتابع السجل مباشرة
        </p>
      </div>

      <div className="flex flex-wrap gap-4 mb-6">
        {TASKS.map((task) => (
          <button
            key={task.type}
            type="button"
            onClick={() => runTask(task.type)}
            disabled={running !== null}
            className={`px-6 py-3 rounded-xl font-black transition ${
              running === task.type
                ? "bg-slate-400 text-white cursor-wait"
                : "bg-navy text-white hover:bg-slate-800"
            } disabled:opacity-50 disabled:cursor-not-allowed`}
          >
            <span className="flex flex-col items-center leading-tight">
              <span>{running === task.type ? "جارِ السحب..." : task.label}</span>
              <span className="text-xs font-bold opacity-60">{task.hint}</span>
            </span>
          </button>
        ))}
      </div>

      <pre
        ref={logRef}
        className="bg-navy text-green-400 rounded-2xl p-5 h-96 overflow-y-auto text-sm leading-relaxed whitespace-pre-wrap font-mono"
        dir="ltr"
      >
        {log || "سجل التنفيذ سيظهر هنا..."}
      </pre>
    </div>
  );
}
