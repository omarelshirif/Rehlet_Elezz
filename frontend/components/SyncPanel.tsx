"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { SESSION_ENDED_STATUS, SessionEndedNote } from "@/components/EmployeeFormNotes";
import SyncCityPicker from "@/components/SyncCityPicker";
import SyncPhonePulls from "@/components/SyncPhonePulls";
import SyncSourceKeys from "@/components/SyncSourceKeys";
import SyncTaskRow from "@/components/SyncTaskRow";
import { isManualTask, MANUAL_TASKS, timeAgo, timeUntil, type ManualTask, type SyncStatus } from "@/lib/sync";

const STATUS_REFRESH_MS = 30_000;

type PerTask<T> = Record<ManualTask, T>;
/** Whether the last read of the status worked; the panel keeps showing the last one that did. */
type Reading = "ok" | "failed" | "session-ended";

const NOTHING_RUNNING: PerTask<boolean> = {
  ads: false, requests: false, aqar: false, marketing: false, haraj: false, wasalt: false, propertyfinder: false,
};
// Takes most of an hour, nearly all of it waiting on its source: the hourly cycle gives it a
// thread of its own too (LONG_TASKS in listings/background.py).
const RUNS_BESIDE_THE_QUEUE: readonly ManualTask[] = ["marketing"];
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

const DOTS = { running: "bg-emerald-500", stopped: "bg-red-500", unknown: "bg-slate-300" } as const;

/** What the schedule is doing, as the scheduler itself reports it: not the setting alone,
 * which stays "on" while the window that runs the scheduler is closed. */
function scheduleLine(status: SyncStatus, now: number): { state: keyof typeof DOTS; text: string } {
  if (!status.background_enabled) return { state: "stopped", text: "السحب التلقائي متوقف" };
  const every = `السحب التلقائي كل ${status.interval_minutes} دقيقة`;
  const scheduler = status.scheduler;
  if (!scheduler) return { state: "unknown", text: every };
  if (!scheduler.alive) {
    return {
      state: "stopped",
      text: `${every}، لكن المجدول لم يعمل منذ أكثر من 5 دقائق. تأكد أن نافذة المنصة تعمل على هذا الجهاز`,
    };
  }
  const next = timeUntil(scheduler.next_cycle_at, now);
  // A cycle whose time has come starts on the scheduler's next round, within a minute or two.
  const cycle = next ? `الدورة القادمة ${next}` : scheduler.next_cycle_at ? "الدورة القادمة تبدأ خلال لحظات" : "";
  return { state: "running", text: [`${every} · المجدول يعمل`, cycle].filter(Boolean).join(" · ") };
}

interface Props {
  /** The status as the page read it on the server, and when, so the panel opens filled in. */
  initialStatus: SyncStatus;
  initialNow: number;
}

export default function SyncPanel({ initialStatus, initialNow }: Props) {
  const [status, setStatus] = useState(initialStatus);
  const [now, setNow] = useState(initialNow);
  const [reading, setReading] = useState<Reading>("ok");
  const [running, setRunning] = useState(NOTHING_RUNNING);
  const [logs, setLogs] = useState(NO_LOGS);
  const [openLogs, setOpenLogs] = useState(NOTHING_RUNNING);
  // Waiting for their turn after "اسحب الكل".
  const [queued, setQueued] = useState(NOTHING_RUNNING);
  // Synchronous guard: state updates aren't visible until the next render.
  const activeTasks = useRef(new Set<ManualTask>());
  const queueRunning = useRef(false);

  const refreshStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/employee/sync/status");
      if (!res.ok) {
        setReading(res.status === SESSION_ENDED_STATUS ? "session-ended" : "failed");
        return;
      }
      setStatus((await res.json()) as SyncStatus);
      setNow(Date.now());
      setReading("ok");
    } catch {
      setReading("failed");
    }
  }, []);

  useEffect(() => {
    const timer = setInterval(refreshStatus, STATUS_REFRESH_MS);
    return () => clearInterval(timer);
  }, [refreshStatus]);

  const isBusy = (task: ManualTask) =>
    running[task] || status.tasks.find((row) => row.task === task)?.status === "running";

  const appendLog = (task: ManualTask, chunk: string) => {
    setLogs((prev) => ({ ...prev, [task]: prev[task] + chunk }));
  };

  const runTask = async (task: ManualTask) => {
    if (activeTasks.current.has(task)) return;
    activeTasks.current.add(task);
    setQueued((prev) => ({ ...prev, [task]: false }));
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

  // The way the hourly cycle runs them: the long one beside the rest, the rest one after
  // another. Started together they wait on each other's writes and lose items to a locked database.
  const runAll = async () => {
    if (queueRunning.current) return;
    queueRunning.current = true;
    const waiting = MANUAL_TASKS.filter((task) => !isBusy(task));
    const inTurn = waiting.filter((task) => !RUNS_BESIDE_THE_QUEUE.includes(task));
    setQueued((prev) => ({ ...prev, ...Object.fromEntries(inTurn.map((task) => [task, true])) }));
    try {
      waiting.filter((task) => RUNS_BESIDE_THE_QUEUE.includes(task)).forEach((task) => void runTask(task));
      for (const task of inTurn) await runTask(task);
    } finally {
      queueRunning.current = false;
      setQueued(NOTHING_RUNNING);
    }
  };

  const allBusy = MANUAL_TASKS.every((task) => isBusy(task) || queued[task]);
  const schedule = scheduleLine(status, now);
  const lastPass = status.scheduler?.last_match_pass_at ?? null;

  return (
    <div className="mt-10">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="page-title">مزامنة البيانات</h1>
          <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-600">
            <span className="flex items-center gap-2">
              <span className={`h-2 w-2 shrink-0 rounded-full ${DOTS[schedule.state]}`} aria-hidden="true" />
              {schedule.text}
            </span>
            {lastPass && (
              <span>
                آخر حساب للتوافقات: {timeAgo(lastPass, now)}
                {status.scheduler?.last_match_pass_ok === false && (
                  <span className="font-medium text-red-600"> (لم يكتمل)</span>
                )}
              </span>
            )}
            {status.pending_matches > 0 && (
              <span>{status.pending_matches.toLocaleString("en-US")} في انتظار حساب التوافقات</span>
            )}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void runAll()}
          disabled={allBusy}
          className="btn btn-accent text-sm hover:opacity-90 disabled:cursor-not-allowed"
        >
          {allBusy ? "جارِ سحب الكل" : "اسحب الكل الآن"}
        </button>
      </div>

      {reading !== "ok" && (
        <div className="card mb-4 flex flex-wrap items-center justify-between gap-3 p-4 text-sm">
          {reading === "session-ended" ? (
            <SessionEndedNote
              what="انتهت جلسة الدخول، فتوقف تحديث حالة السحب."
              then="، ثم عد إلى هنا واضغط «إعادة المحاولة»."
            />
          ) : (
            <p role="alert" className="font-medium text-red-600">
              تعذر تحديث حالة السحب. المعروض هو آخر ما وصل، وقد لا يكون الحالي.
            </p>
          )}
          <button type="button" onClick={() => void refreshStatus()} className="btn btn-outline btn-sm">
            إعادة المحاولة
          </button>
        </div>
      )}

      <SyncCityPicker onSaved={refreshStatus} />
      <SyncSourceKeys keys={status.keys} onChanged={refreshStatus} />
      <SyncPhonePulls pulls={status.phone_pulls} />

      <div className="card mt-4 overflow-x-auto">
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
            {status.tasks.map((row) => {
              const task = row.task;
              if (!isManualTask(task)) return null;
              return (
                <SyncTaskRow
                  key={task}
                  task={row}
                  now={now}
                  runningHere={running[task]}
                  queuedHere={queued[task]}
                  waitingInCycle={row.waiting === true}
                  log={logs[task]}
                  logOpen={openLogs[task]}
                  onRun={() => void runTask(task)}
                  onToggleLog={() => setOpenLogs((prev) => ({ ...prev, [task]: !prev[task] }))}
                />
              );
            })}
            {status.automatic.map((row) => (
              <SyncTaskRow key={row.task} task={row} now={now} waitingInCycle={row.waiting === true} />
            ))}
          </tbody>
        </table>
      </div>

      {status.cities.length > 0 && (
        <p className="mt-3 text-xs text-slate-500">
          كل سحب يشمل {status.cities.join(" و")}: آخر 30 يومًا في أول مرة، وبعدها الجديد فقط.
          وصلت يأخذ الأحدث تحديثًا في كل مرة، بحد أقصى 800 إعلان من كل قسم.
          بروبرتي فايندر يراجع قائمة المدينة كاملة مرة في اليوم.
        </p>
      )}
    </div>
  );
}
