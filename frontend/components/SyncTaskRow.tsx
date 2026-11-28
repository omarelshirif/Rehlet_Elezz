"use client";

import { useEffect, useRef } from "react";
import { exactTime, plainMessage, TASK_LABELS, timeAgo, type SyncTaskStatus } from "@/lib/sync";

interface Props {
  task: SyncTaskStatus;
  /** When the panel last asked Django, so "قبل 5 دقائق" is worked out without reading the clock while rendering. */
  now: number;
  /** Started from this page and still streaming its log. */
  runningHere?: boolean;
  /** Waiting for its turn after "اسحب الكل": the pulls run one after another. */
  queuedHere?: boolean;
  /** The hourly cycle is going through its queue and hasn't reached this one yet. */
  waitingInCycle?: boolean;
  log?: string;
  logOpen?: boolean;
  /** Left out for the tasks that only the schedule runs. */
  onRun?: () => void;
  onToggleLog?: () => void;
}

const SOURCE_TAGS = {
  "ديل أب": "bg-navy/5 text-navy",
  "عقار": "bg-gold/15 text-gold-deep",
  "حراج": "bg-emerald-50 text-emerald-800",
  "وصلت": "bg-violet-50 text-violet-800",
  "بروبرتي فايندر": "bg-rose-50 text-rose-800",
} as const;

const LOOKS = {
  running: { text: "يعمل الآن", dot: "bg-gold motion-safe:animate-pulse", word: "text-gold-deep", edge: "border-s-gold" },
  success: { text: "نجح", dot: "bg-emerald-500", word: "text-emerald-700", edge: "border-s-emerald-500" },
  failed: { text: "فشل", dot: "bg-red-500", word: "text-red-600", edge: "border-s-red-500" },
  idle: { text: "لم يعمل بعد", dot: "bg-slate-300", word: "text-slate-500", edge: "border-s-slate-200" },
  queued: { text: "في الانتظار", dot: "bg-slate-400", word: "text-slate-600", edge: "border-s-slate-300" },
} as const;

export default function SyncTaskRow({
  task, now, runningHere = false, queuedHere = false, waitingInCycle = false, log = "", logOpen = false, onRun, onToggleLog,
}: Props) {
  const logRef = useRef<HTMLPreElement>(null);

  useEffect(() => {
    // Keep the newest line of a running log in view.
    const element = logRef.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [log, logOpen]);

  const busy = runningHere || task.status === "running";
  const waiting = queuedHere && !busy;
  // Its turn in the cycle's queue is coming; the button stays, as it was, for a run right now.
  const inCycleLine = waitingInCycle && !busy && !waiting;
  const look = LOOKS[busy ? "running" : waiting || inCycleLine ? "queued" : task.status];
  const { label, source } = TASK_LABELS[task.task] ?? { label: task.task };
  const lastSuccess = timeAgo(task.last_success_at, now) || "لم ينجح بعد";
  const failed = !busy && task.status === "failed";
  const result = busy ? "" : plainMessage(task.last_message);
  const detail = busy
    ? task.last_started_at && `بدأ ${timeAgo(task.last_started_at, now)}`
    : inCycleLine
      ? "دوره في الدورة الجارية"
      : failed && timeAgo(task.last_finished_at, now);

  return (
    <>
      <tr className="border-t border-line align-top">
        <td className={`border-s-[3px] ${look.edge} px-3 py-3 sm:px-4`}>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-bold text-navy">{label}</span>
            {source && (
              <span
                className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${
                  SOURCE_TAGS[source]
                }`}
              >
                {source}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500 sm:hidden">آخر نجاح: {lastSuccess}</p>
          {result && (
            <p className={`mt-1 break-words text-xs lg:hidden ${failed ? "text-red-600" : "text-slate-500"}`}>{result}</p>
          )}
        </td>

        <td className="px-2 py-3 whitespace-nowrap sm:px-3">
          <span className={`flex items-center gap-2 text-sm font-bold ${look.word}`}>
            <span className={`h-2 w-2 rounded-full ${look.dot}`} aria-hidden="true" />
            {look.text}
          </span>
          {detail && <span className="mt-0.5 block ps-4 text-xs text-slate-500">{detail}</span>}
        </td>

        <td className="hidden px-3 py-3 text-sm whitespace-nowrap text-slate-600 sm:table-cell" title={exactTime(task.last_success_at)}>
          {lastSuccess}
        </td>

        <td className={`hidden px-3 py-3 text-sm break-words lg:table-cell ${failed ? "text-red-600" : "text-slate-600"}`}>
          {result}
        </td>

        <td className="px-2 py-3 sm:px-4">
          <div className="flex flex-col-reverse items-end gap-1 sm:flex-row sm:items-center sm:justify-end sm:gap-2">
            {log && onToggleLog && (
              <button
                type="button"
                onClick={onToggleLog}
                aria-expanded={logOpen}
                className="rounded-lg px-2.5 py-1.5 text-sm font-medium whitespace-nowrap text-slate-600 hover:bg-slate-100"
              >
                {logOpen ? "إخفاء السجل" : "السجل"}
              </button>
            )}
            {onRun ? (
              <button
                type="button"
                onClick={onRun}
                disabled={busy || waiting}
                className="btn btn-primary px-4 py-1.5 text-sm hover:bg-slate-700 disabled:cursor-wait disabled:bg-slate-300"
              >
                {busy ? "جارِ السحب" : waiting ? "في الانتظار" : "اسحب"}
              </button>
            ) : (
              <span className="text-xs whitespace-nowrap text-slate-500">تلقائي</span>
            )}
          </div>
        </td>
      </tr>

      {logOpen && log && (
        <tr>
          <td colSpan={5} className="px-4 pb-4">
            <pre
              ref={logRef}
              className="max-h-72 overflow-y-auto rounded-lg bg-navy p-4 font-sans text-sm leading-relaxed break-words whitespace-pre-wrap text-emerald-200"
            >
              {log}
            </pre>
          </td>
        </tr>
      )}
    </>
  );
}
