"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const TASKS = [
  { type: "ads", label: "سحب الإعلانات من ديل أب", hint: "DealApp" },
  { type: "requests", label: "سحب الطلبات من ديل أب", hint: "DealApp" },
  { type: "aqar", label: "سحب الإعلانات من عقار", hint: "Aqar" },
] as const;

const STATUS_REFRESH_MS = 30_000;

type TaskType = (typeof TASKS)[number]["type"];

interface TaskStatus {
  task: TaskType;
  status: "idle" | "running" | "success" | "failed";
  last_started_at: string | null;
  last_success_at: string | null;
  last_message: string;
}

interface SyncStatus {
  background_enabled: boolean;
  interval_minutes: number;
  tasks: TaskStatus[];
  pending_matches: number;
  backup: {
    status: TaskStatus["status"];
    last_success_at: string | null;
    last_message: string;
  };
}

function formatTime(value: string | null): string {
  return value ? new Date(value).toLocaleString("ar-EG") : "لم يتم بعد";
}

export default function SyncPanel() {
  const [running, setRunning] = useState<Record<TaskType, boolean>>({
    ads: false,
    requests: false,
    aqar: false,
  });
  const [logs, setLogs] = useState<Record<TaskType, string>>({
    ads: "",
    requests: "",
    aqar: "",
  });
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const logRefs = useRef<Partial<Record<TaskType, HTMLPreElement | null>>>({});
  // Synchronous guard: state updates aren't visible until the next render.
  const activeTasks = useRef(new Set<TaskType>());

  const refreshStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/employee/sync/status");
      if (res.ok) setStatus((await res.json()) as SyncStatus);
    } catch {
      // Keep showing the last known status until the next refresh.
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(refreshStatus, 0);
    const timer = setInterval(refreshStatus, STATUS_REFRESH_MS);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [refreshStatus]);

  const taskStatus = (type: TaskType) => status?.tasks.find((t) => t.task === type);
  const isBusy = (type: TaskType) => running[type] || taskStatus(type)?.status === "running";

  const appendLog = (taskType: TaskType, chunk: string) => {
    setLogs((prev) => ({ ...prev, [taskType]: prev[taskType] + chunk }));
    requestAnimationFrame(() => {
      const el = logRefs.current[taskType];
      el?.scrollTo({ top: el.scrollHeight });
    });
  };

  const runTask = async (taskType: TaskType) => {
    if (activeTasks.current.has(taskType)) return;
    activeTasks.current.add(taskType);
    setRunning((prev) => ({ ...prev, [taskType]: true }));
    setLogs((prev) => ({ ...prev, [taskType]: `>> بدء المهمة: ${taskType}\n` }));

    try {
      const res = await fetch(`/api/employee/sync/${taskType}`, {
        method: "POST",
      });

      if (!res.body) {
        const data = await res.json().catch(() => ({}));
        appendLog(taskType, `\n[خطأ] ${data.error || "لم يتم استلام رد من الخادم"}\n`);
        return;
      }

      if (!res.ok) {
        const text = await res.text().catch(() => "");
        appendLog(taskType, `\n[خطأ ${res.status}] ${text}\n`);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();

      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        appendLog(taskType, decoder.decode(value, { stream: true }));
      }

      appendLog(taskType, "\n>> اكتملت المهمة.\n");
    } catch (err) {
      appendLog(taskType, `\n[خطأ] ${err instanceof Error ? err.message : "خطأ غير متوقع"}\n`);
    } finally {
      activeTasks.current.delete(taskType);
      setRunning((prev) => ({ ...prev, [taskType]: false }));
      void refreshStatus();
    }
  };

  const runAll = () => {
    TASKS.filter((task) => !isBusy(task.type)).forEach((task) => void runTask(task.type));
  };

  const allBusy = TASKS.every((task) => isBusy(task.type));

  return (
    <div className="mt-10">
      <h2 className="text-2xl font-bold text-navy mb-1">مزامنة البيانات</h2>
      <p className="text-slate-500 font-normal mb-1">
        السحب محدد على مدينة الرياض فقط، ويتضمن آخر 30 يومًا وكل جديد بعدها
      </p>
      <p className="text-slate-500 font-normal mb-4">
        {status &&
          (status.background_enabled
            ? `السحب التلقائي يعمل كل ${status.interval_minutes} دقيقة، والمطابقة تعمل باستمرار`
            : "السحب التلقائي متوقف")}
        {status && status.pending_matches > 0
          ? ` · ${status.pending_matches} في انتظار المطابقة`
          : ""}
      </p>

      {status && (
        <p
          className={`text-sm font-medium mb-4 ${
            status.backup.status === "failed" ? "text-red-600" : "text-slate-500"
          }`}
        >
          {status.backup.status === "failed"
            ? `فشلت آخر نسخة احتياطية: ${status.backup.last_message}`
            : `آخر نسخة احتياطية: ${formatTime(status.backup.last_success_at)}`}
        </p>
      )}

      <button
        type="button"
        onClick={runAll}
        disabled={allBusy}
        className="w-full mb-4 px-6 py-3 rounded-lg font-bold bg-gold text-navy hover:opacity-90 transition disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {allBusy ? "جارِ السحب من المصادر الثلاثة..." : "تشغيل الثلاثة الآن بالتوازي"}
      </button>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {TASKS.map((task) => {
          const current = taskStatus(task.type);
          const inBackground = !running[task.type] && current?.status === "running";

          return (
            <div key={task.type} className="min-w-0">
              <button
                type="button"
                onClick={() => runTask(task.type)}
                disabled={isBusy(task.type)}
                className={`w-full mb-2 px-4 py-3 rounded-lg font-bold transition ${
                  isBusy(task.type)
                    ? "bg-slate-400 text-white cursor-wait"
                    : "bg-navy text-white hover:bg-slate-800"
                }`}
              >
                <span className="flex flex-col items-center leading-tight">
                  <span>
                    {inBackground
                      ? "يعمل في الخلفية..."
                      : running[task.type]
                        ? "جارِ السحب..."
                        : task.label}
                  </span>
                  <span className="text-xs font-medium opacity-60">{task.hint}</span>
                </span>
              </button>

              <p className="text-xs font-medium text-slate-500 mb-1">
                آخر تشغيل ناجح: {formatTime(current?.last_success_at ?? null)}
              </p>
              {current?.status === "failed" && (
                <p className="text-xs font-medium text-red-600 mb-1">
                  فشل آخر تشغيل: {current.last_message}
                </p>
              )}

              <pre
                ref={(el) => {
                  logRefs.current[task.type] = el;
                }}
                className="bg-navy text-green-400 rounded-xl p-4 h-96 overflow-y-auto text-xs leading-relaxed whitespace-pre-wrap break-words font-mono"
                dir="ltr"
              >
                {logs[task.type] ||
                  current?.last_message ||
                  "سجل التشغيل اليدوي سيظهر هنا..."}
              </pre>
            </div>
          );
        })}
      </div>
    </div>
  );
}
