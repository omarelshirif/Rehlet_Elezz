// Shapes of Django's sync endpoints (listings/api/views.py: SyncStatusAPIView,
// SyncCitiesAPIView) and how the sync panel words them.

export type SyncRunStatus = "idle" | "running" | "success" | "failed";

/** The pulls an employee can start from the panel, in the order Django reports them. */
export const MANUAL_TASKS = ["ads", "requests", "aqar", "marketing", "haraj", "wasalt", "propertyfinder"] as const;
export type ManualTask = (typeof MANUAL_TASKS)[number];

export interface SyncTaskStatus {
  task: string;
  status: SyncRunStatus;
  last_started_at: string | null;
  last_finished_at: string | null;
  last_success_at: string | null;
  last_message: string;
  /** Owed by the cycle now running and not started yet; absent from an older API. */
  waiting?: boolean;
}

/** What the background scheduler of the running platform is really doing. */
export interface SyncScheduler {
  /** Whether its loop went round in the last five minutes. */
  alive: boolean;
  next_cycle_at: string | null;
  /** The last pass that worked out matches for what was waiting, and whether it finished. */
  last_match_pass_at: string | null;
  last_match_pass_ok: boolean | null;
}

/** What the panel may know about a source's account key: that there is one, never what it is. */
export interface SourceKeyStatus {
  source: string;
  label: string;
  use: string;
  /** "page": saved on the sync page. "environment": still the one from the .env file. */
  origin: "page" | "environment" | null;
  saved_at: string | null;
  expires_at: string | null;
  expired: boolean;
  refused_at: string | null;
}

/** One source's daily number limit: `used` counts against it over the last 24 hours. */
export interface PhonePullStatus {
  source: string;
  label: string;
  automatic: boolean;
  limit: number;
  used: number;
  /** Of what was used, how many gave a number. */
  found: number;
  /** Customers with an open request and no number who haven't been asked about yet. */
  waiting: number;
}

export interface SyncStatus {
  background_enabled: boolean;
  interval_minutes: number;
  tasks: SyncTaskStatus[];
  automatic: SyncTaskStatus[];
  cities: string[];
  keys: SourceKeyStatus[];
  phone_pulls: PhonePullStatus[];
  pending_matches: number;
  /** Absent from an older API: the panel then says only what the setting is. */
  scheduler?: SyncScheduler;
}

export interface SyncCity {
  id: number;
  name: string;
  is_selected: boolean;
  dealapp: boolean;
  aqar: boolean;
}

export interface SyncCitiesResponse {
  max_selected: number;
  cities: SyncCity[];
}

export type SyncSource = "ديل أب" | "عقار" | "حراج" | "وصلت" | "بروبرتي فايندر";

interface TaskLabel {
  label: string;
  /** Where the data comes from; the scheduled-only tasks have none. */
  source?: SyncSource;
}

export const TASK_LABELS: Readonly<Record<string, TaskLabel>> = {
  ads: { label: "إعلانات ديل أب", source: "ديل أب" },
  requests: { label: "طلبات العملاء", source: "ديل أب" },
  aqar: { label: "إعلانات عقار", source: "عقار" },
  marketing: { label: "عقارات الملاك والوسطاء", source: "ديل أب" },
  haraj: { label: "إعلانات حراج", source: "حراج" },
  wasalt: { label: "إعلانات وصلت", source: "وصلت" },
  propertyfinder: { label: "إعلانات بروبرتي فايندر", source: "بروبرتي فايندر" },
  check_listings: { label: "فحص الإعلانات المنتهية" },
  backup_data: { label: "النسخة الاحتياطية" },
  haraj_phones: { label: "أرقام حراج (الأحدث أولًا)" },
  dealapp_phones: { label: "أرقام ديل أب (الأحدث أولًا)" },
  indicator_prices: { label: "أسعار الأحياء (المؤشرات العقارية)" },
  duplicates: { label: "إخفاء الإعلانات المكررة بين المصادر" },
  clean_images: { label: "إزالة بيانات المعلنين من الصور" },
};

export function isManualTask(task: string): task is ManualTask {
  return (MANUAL_TASKS as readonly string[]).includes(task);
}

/** A command's last line as the panel shows it: sources of the text decorate it with emoji,
 * which say nothing in a table of results. */
export function plainMessage(message: string): string {
  return message.replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}\u{200D}]/gu, "").replace(/\s+/g, " ").trim();
}

const RELATIVE = new Intl.RelativeTimeFormat("ar-u-nu-latn", { numeric: "always" });
const ABSOLUTE = new Intl.DateTimeFormat("ar-EG-u-nu-latn", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Riyadh",
});

/** "قبل 12 دقيقة" for the last day, the date and hour after that. */
export function timeAgo(value: string | null, now: number): string {
  if (!value) return "";
  const then = new Date(value).getTime();
  const minutes = Math.round((now - then) / 60_000);
  if (minutes < 1) return "الآن";
  if (minutes < 60) return RELATIVE.format(-minutes, "minute");
  if (minutes < 24 * 60) return RELATIVE.format(-Math.round(minutes / 60), "hour");
  return ABSOLUTE.format(then);
}

/** "خلال 12 دقيقة" for a moment still to come; empty once it has passed or when there is none. */
export function timeUntil(value: string | null, now: number): string {
  if (!value) return "";
  const minutes = Math.round((new Date(value).getTime() - now) / 60_000);
  if (minutes < 1) return "";
  return minutes < 60 ? RELATIVE.format(minutes, "minute") : RELATIVE.format(Math.round(minutes / 60), "hour");
}

export function exactTime(value: string | null): string {
  return value ? ABSOLUTE.format(new Date(value)) : "";
}

/** Letters the sources write two ways, so a search finds "أبها" and "ابها" alike. */
export function searchKey(text: string): string {
  return text
    .replace(/[أإآ]/g, "ا")
    .replace(/ة/g, "ه")
    .replace(/ى/g, "ي")
    .replace(/\s+/g, " ")
    .trim();
}
