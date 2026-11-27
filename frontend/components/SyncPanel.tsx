"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import SyncCityPicker from "@/components/SyncCityPicker";
import SyncPhonePulls from "@/components/SyncPhonePulls";
import SyncSourceKeys from "@/components/SyncSourceKeys";
import SyncTaskRow from "@/components/SyncTaskRow";
import { isManualTask, MANUAL_TASKS, type ManualTask, type SyncStatus } from "@/lib/sync";

const STATUS_REFRESH_MS = 30_000;

type PerTask<T> = Record<ManualTask, T>;

const NOTHING_RUNNING: PerTask<boolean> = {
  ads: false, requests: false, aqar: false, marketing: false, haraj: false, wasalt: false, propertyfinder: false,
};
const NO_LOGS: PerTask<string> = {
  ads: "", requests: "", aqar: "", marketing: "", haraj: "", wasalt: "", propertyfinder: "",
};

function errorText(data: unknown): string {
  if (typeof data === "object" && data !== null) {
    if ("error" in data && typeof data.error === "string") return data.error;
    if ("detail" in data && typeof data.detail === "string") return data.detail;
  }
  return "لم يتم استلام رد من الخادم";
}

export default function SyncPanel() {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [now, setNow] = useState(0);
  const [running, setRunning] = useState(NOTHING_RUNNING);
  const [logs, setLogs] = useState(NO_LOGS);
  const [openLogs, setOpenLogs] = useState(NOTHING_RUNNING);
  // Synchronous guard: state updates aren't visible until the next render.
  const activeTasks = useRef(new Set<ManualTask>());

  const refreshStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/employee/sync/status");
      if (!res.ok) return;
      setStatus((await res.json()) as SyncStatus);
      setNow(Date.now());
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

  const isBusy = (task: ManualTask) =>
    running[task] || status?.tasks.find((row) => row.task === task)?.status === "running";

  const appendLog = (task: ManualTask, chunk: string) => {
    setLogs((prev) => ({ ...prev, [task]: prev[task] + chunk }));
  };

  const runTask = async (task: ManualTask) => {
    if (activeTasks.current.has(task)) return;
    activeTasks.current.add(task);
    setRunning((prev) => ({ ...prev, [task]: true }));
    setLogs((prev) => ({ ...prev, [task]: ">> بدء السحب\n" }));
    setOpenLogs((prev) => ({ ...prev, [task]: true }));

    try {
      const res = await fetch(`/api/employee/sync/${task}`, { method: "POST" });

      if (!res.ok || !res.body) {
        const data: unknown = await res.json().catch(() => null);
        appendLog(task, `\n[خطأ ${res.status}] ${errorText(data)}\n`);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        appendLog(task, decoder.decode(value, { stream: true }));
      }
      appendLog(task, "\n>> انتهى السحب.\n");
    } catch (err) {
      appendLog(task, `\n[خطأ] ${err instanceof Error ? err.message : "خطأ غير متوقع"}\n`);
    } finally {
      activeTasks.current.delete(task);
      setRunning((prev) => ({ ...prev, [task]: false }));
      void refreshStatus();
    }
  };

  const runAll = () => {
    MANUAL_TASKS.filter((task) => !isBusy(task)).forEach((task) => void runTask(task));
  };

  const allBusy = MANUAL_TASKS.every(isBusy);

  return (
    <div className="mt-10">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-bold text-navy">مزامنة البيانات</h2>
          {status && (
            <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-600">
              <span className="flex items-center gap-2">
                <span
                  className={`h-2 w-2 rounded-full ${status.background_enabled ? "bg-emerald-500" : "bg-red-500"}`}
                  aria-hidden="true"
                />
                {status.background_enabled
                  ? `السحب التلقائي كل ${status.interval_minutes} دقيقة`
                  : "السحب التلقائي متوقف"}
              </span>
              {status.pending_matches > 0 && (
                <span>{status.pending_matches.toLocaleString("en-US")} في انتظار المطابقة</span>
              )}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={runAll}
          disabled={allBusy || !status}
          className="rounded-lg bg-gold px-5 py-2 text-sm font-bold text-navy transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {allBusy ? "جارِ سحب الكل" : "اسحب الكل الآن"}
        </button>
      </div>

      <SyncCityPicker onSaved={refreshStatus} />
      {status && <SyncSourceKeys keys={status.keys} onChanged={refreshStatus} />}
      {status && <SyncPhonePulls pulls={status.phone_pulls} />}

      <div className="mt-4 overflow-x-auto rounded-xl border border-line bg-white">
        <table className="w-full text-start">
          <thead className="table-head">
            <tr>
              <th scope="col" className="px-4 py-2.5 text-start font-medium">السحب</th>
              <th scope="col" className="px-3 py-2.5 text-start font-medium">الحالة</th>
              <th scope="col" className="hidden px-3 py-2.5 text-start font-medium sm:table-cell">آخر نجاح</th>
              <th scope="col" className="hidden px-3 py-2.5 text-start font-medium lg:table-cell">آخر نتيجة</th>
              <th scope="col" className="px-4 py-2.5">
                <span className="sr-only">تشغيل</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {!status && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-sm text-slate-500">
                  جارِ تحميل حالة السحب...
                </td>
              </tr>
            )}
            {status?.tasks.map((row) => {
              const task = row.task;
              if (!isManualTask(task)) return null;
              return (
                <SyncTaskRow
                  key={task}
                  task={row}
                  now={now}
                  runningHere={running[task]}
                  log={logs[task]}
                  logOpen={openLogs[task]}
                  onRun={() => void runTask(task)}
                  onToggleLog={() => setOpenLogs((prev) => ({ ...prev, [task]: !prev[task] }))}
                />
              );
            })}
            {status?.automatic.map((row) => <SyncTaskRow key={row.task} task={row} now={now} />)}
          </tbody>
        </table>
      </div>

      {status && status.cities.length > 0 && (
        <p className="mt-3 text-xs text-slate-500">
          كل سحب يشمل {status.cities.join(" و")}: آخر 30 يومًا في أول مرة، وبعدها الجديد فقط.
          وصلت يأخذ الأحدث تحديثًا في كل مرة، بحد أقصى 800 إعلان من كل قسم.
          بروبرتي فايندر يراجع قائمة المدينة كاملة مرة في اليوم.
        </p>
      )}
    </div>
  );
}
