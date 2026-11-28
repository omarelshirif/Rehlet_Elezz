// What the visitor forms share: sending, saying why a send failed and at which field, and where
// to go after signing in.
import { ApiError } from "@/lib/api";

const ARABIC = /[؀-ۿ]/;
const CHECK_MARKED_FIELDS = "راجع الحقول المشار إليها في النموذج ثم أعد الإرسال.";

/** POSTs JSON to one of this site's own handlers and returns what it answered. An answer that
 * isn't a success is thrown as an ApiError, the way lib/api's calls to Django are. */
export async function postJson(path: string, body: unknown): Promise<unknown> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data: unknown = await res.json().catch(() => undefined);
  if (!res.ok) throw new ApiError(res.status, `Request failed: ${res.status}`, data);
  return data;
}

/**
 * Django's message for each field it refused ({customer_phone: ["..."]}), under the field's
 * name, for the form to show beside that field. Only what is written in Arabic: an English
 * sentence in an Arabic form tells the visitor nothing, so such a field gets the form's own
 * words for it from `fallback`, or is left to the general message.
 */
export function fieldProblems(data: unknown, fallback: Readonly<Record<string, string>> = {}): Record<string, string> {
  if (typeof data !== "object" || data === null) return {};
  const problems: Record<string, string> = {};
  for (const [field, messages] of Object.entries(data)) {
    // "detail" is Django's word about the whole request, not about a field.
    if (field === "detail") continue;
    const first: unknown = Array.isArray(messages) ? messages[0] : messages;
    const message = typeof first === "string" && ARABIC.test(first) ? first : fallback[field];
    if (message) problems[field] = message;
  }
  return problems;
}

/** What Django said about the request as a whole, when it said it in Arabic. */
function detailOf(data: unknown): string | null {
  if (typeof data !== "object" || data === null || !("detail" in data)) return null;
  return typeof data.detail === "string" && ARABIC.test(data.detail) ? data.detail : null;
}

/**
 * Why a form could not be sent, in words that say whose problem it is: the visitor's input,
 * their session, or the service. `shownByField` names the fields the form shows a refusal
 * beside: for those this only points at them, and a refusal of any other field is said here.
 */
export function sendProblem(err: unknown, shownByField: readonly string[] = []): string {
  // Not an answer from the service at all: the request never arrived.
  if (!(err instanceof ApiError)) return "تعذّر الاتصال بالخدمة. تحقق من اتصالك ثم حاول مرة أخرى.";
  if (err.status === 429) return "عدد المحاولات كبير، يرجى المحاولة لاحقًا.";
  if (err.status === 401 || err.status === 403) return "انتهت جلستك. سجّل الدخول من جديد ثم أعد الإرسال.";
  if (err.status >= 500) return "الخدمة غير متاحة حاليًا، والخطأ ليس في بياناتك. حاول مرة أخرى بعد قليل.";
  const problems = Object.entries(fieldProblems(err.data));
  const elsewhere = problems.find(([field]) => !shownByField.includes(field));
  if (elsewhere) return elsewhere[1];
  if (problems.length > 0) return CHECK_MARKED_FIELDS;
  return detailOf(err.data) ?? "تحقق من صحة البيانات المدخلة ثم حاول مرة أخرى.";
}

/** The page to return to after signing in, when the address names one of this site's own.
 * Another site's address ("https://…", "//host") is dropped: the sign-in page must not send
 * people wherever a link tells it to. */
export function safeNext(value: string | string[] | undefined): string | null {
  return typeof value === "string" && /^\/(?![/\\])/.test(value) ? value : null;
}
