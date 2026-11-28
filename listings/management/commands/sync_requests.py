import asyncio
import random
from collections import Counter

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from asgiref.sync import sync_to_async
from django.utils import timezone
from listings.request_wishes import wishes_from_note
from listings.customers import claim_phone, note_name, seeker_kind
from listings.models import PropertyRequest, Customer, SyncProgress
from listings.phones import is_under_review, normalize_phone, pulled_today, pulls_left
from listings.source_keys import DEALAPP as DEALAPP_KEY, get_key, mark_refused
from listings.sync_city import DEALAPP, progress_for, region_of, same_city, selected_cities
from listings.phone_pulls import counts_as_ask, record_ask
from listings.sync_runner import (
    asave_synced, checkpoint_may_move, describe_item_errors, error_kind, failed_items_ending, parse_api_datetime,
    recent_cutoff, result_line, source_datetime,
)

from .sync_ads import KEY_REFUSED, REFUSAL_NOTES, dealapp_refusal


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


def get_random_headers(token: str) -> dict:
    ua         = random.choice(USER_AGENTS)
    is_chrome  = "Chrome" in ua
    is_firefox = "Firefox" in ua

    headers = {
        "authorization":   f"Bearer {token}",
        "accept":          "application/json, text/plain, */*",
        "accept-language": "ar-SA,ar;q=0.9,en-US;q=0.8,en;q=0.7",
        # Not Brotli: nothing here can read it, and a page that came in it was lost.
        "accept-encoding": "gzip, deflate",
        "referer":         "https://dealapp.sa/ar/requests",
        "origin":          "https://dealapp.sa",
        "user-agent":      ua,
        "connection":      "keep-alive",
        "cache-control":   "no-cache",
        "pragma":          "no-cache",
    }

    if is_chrome:
        headers.update({
            "sec-ch-ua":          '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
            "sec-ch-ua-mobile":   "?0",
            "sec-ch-ua-platform": '"Windows"' if "Windows" in ua else '"macOS"',
            "sec-fetch-dest":     "empty",
            "sec-fetch-mode":     "cors",
            "sec-fetch-site":     "same-site",
        })
    elif is_firefox:
        headers.update({
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "te":             "trailers",
        })

    return headers


async def human_delay(min_sec: float = 1.5, max_sec: float = 4.5):
    delay = random.uniform(min_sec, max_sec)
    if random.random() < 0.15:
        delay += random.uniform(3.0, 7.0)
    await asyncio.sleep(delay)


def request_details(item: dict) -> dict:
    """When the customer asked, whether DealApp marks it serious, the customer's own note and
    whether they prefer a new property. Each comes only when DealApp actually sent it, so a
    missing value leaves what's stored alone."""
    fields = {}
    if isinstance(item.get("note"), str):
        fields["customer_note"] = item["note"].strip()
    prefers_new = (item.get("relatedQuestions") or {}).get("preferredNewProperty")
    if isinstance(prefers_new, bool):
        fields["prefers_new"] = prefers_new
    requested = source_datetime(item.get("createdAt"))
    if requested:
        fields["requested_at"] = requested
    if item.get("requestType"):
        fields["is_serious"] = str(item["requestType"]).upper() == "SERIOUS"
    return fields


def client_identity(client: dict) -> str:
    """What the customer signed up on DealApp as, or "" when it doesn't say. The request list
    only tells a seeker from an agent; whether the agent is an owner or a broker comes with
    the request's own page (agentType), which the daily check reads."""
    role = str(client.get("role") or "").upper()
    if role == "CLIENT":
        return Customer.SEEKER
    if role == "REAL_STATE_AGENT":
        return {"OWNER": Customer.OWNER, "BROKER": Customer.BROKER}.get(str(client.get("agentType") or "").upper(), "")
    return ""


DEALAPP_CONTACT_URL = "https://api.dealapp.sa/production/request/{}/communication-interaction"
# Ten requests a page: far more than a month of one city's requests. A list that never says
# it ended must not keep the queue for ever.
MAX_PAGES = 300
# This many contact calls failing one after another ends number pulling for the run.
PHONE_FAILURES_BEFORE_STOP = 3


def contact_method(item: dict) -> str:
    """The way the customer agreed to be reached that hands over a number, or "" when
    they only take chat. DealApp gives the number out through its call and WhatsApp buttons."""
    methods = item.get("notificationMethods") or []
    return next((method for method in ("CALL_PHONE", "WHATSAPP") if method in methods), "")


class Command(BaseCommand):
    help = 'مزامنة الطلبات من DealApp'

    # The account key, read from the sync page's saved keys when a run starts.
    TOKEN = None
    key_refused = False

    PURPOSE_MAP = {"BUY": "للبيع", "RENT": "للإيجار"}

    # The city being pulled; handle() sets it for each chosen city in turn.
    city           = None
    pull_phones    = True
    phone_failures = 0
    phones_pulled  = 0
    phones_missed  = 0
    phone_budget   = None
    # Set afresh for each city by handle(): the requests that failed, and why DealApp refused.
    failed_ids     = frozenset()
    refusal        = None

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit", type=int, default=None,
            help="أقصى عدد طلبات يتم سحبها (افتراضيًا بدون حد أقصى)",
        )
        parser.add_argument(
            "--no-phones", action="store_true",
            help="سحب الطلبات بدون سحب أرقام العملاء",
        )

    async def pull_phone(self, client, customer, item):
        """Asks DealApp for the customer's number the way its call button does, and saves it.

        Each call is recorded by DealApp as this account contacting the request, so it is
        made once: only for a customer with no number yet, on a request this account has
        not contacted, and only where the customer accepts calls or WhatsApp.
        """
        method = contact_method(item)
        # A customer linked to another account is reached on that account's number (same_as is
        # set only where it has one); the link's id is read here, not the other row, which
        # this async code may not fetch.
        reachable = customer.phone or customer.same_as_id
        if not self.pull_phones or reachable or item.get("isCommunicated") or not method:
            return
        if self.phone_budget is None:
            self.phone_budget = pulls_left(await pulled_today().acount())
        if self.phone_budget <= 0:
            self.pull_phones = False
            self.stdout.write(self.style.WARNING(
                f"📵 وصلنا لحد سحب الأرقام ({settings.DEALAPP_PHONE_DAILY_LIMIT} كل 24 ساعة)، الباقي في تشغيل لاحق."
            ))
            return
        request_id = item["_id"]
        await human_delay(2.0, 5.0)
        try:
            resp = await client.patch(
                DEALAPP_CONTACT_URL.format(request_id),
                json={"type": method, "source": {"page": "requestDetails", "request": request_id}},
                headers=get_random_headers(self.TOKEN),
            )
            data = resp.json().get("data") if resp.status_code == 200 else None
        except (httpx.HTTPError, ValueError, AttributeError):
            resp, data = None, None
        phone = normalize_phone(data.get("phone")) if isinstance(data, dict) else None

        if not phone:
            status = resp.status_code if resp is not None else "تعذّر الاتصال"
            self.phone_failures += 1
            self.phones_missed += 1
            self.stdout.write(self.style.WARNING(f"📵 ديل أب لم يرجّع رقم عميل الطلب {request_id} ({status})."))
            if counts_as_ask(resp):
                # DealApp took the contact and gave no number: it still used one of the day's
                # asks, and asking again would only use another.
                self.phone_budget -= 1
                await sync_to_async(record_ask)(request_id)
            # A refused token, a rate limit or a review won't clear within the run; other errors get a few tries.
            under_review = is_under_review(resp)
            if under_review:
                self.stdout.write(self.style.WARNING("📵 حساب ديل أب تحت المراجعة، تواصل مع خدمة عملاء ديل أب."))
            if under_review or status in (403, 429) or self.phone_failures >= PHONE_FAILURES_BEFORE_STOP:
                self.pull_phones = False
                self.stdout.write(self.style.WARNING("📵 تم إيقاف سحب الأرقام لباقي هذا التشغيل."))
            return
        self.phone_failures = 0
        self.phone_budget -= 1

        # The number is who the customer is: one that's already on file means the same person.
        holder = await sync_to_async(claim_phone)(customer, phone, pulled=True)
        if holder is None:
            await sync_to_async(record_ask)(request_id)
            self.stdout.write(self.style.WARNING(
                f"☎️ رقم عميل الطلب {request_id} مسجّل لعميل آخر من ديل أب، فرُبط العميلان ويُتواصل معه على الرقم نفسه."
            ))
            return
        if holder.pk != customer.pk:
            self.stdout.write(f"🔗 رقم عميل الطلب {request_id} مسجّل من قبل، فانضمّت طلباته لنفس العميل.")
        self.phones_pulled += 1

    def _phones_part(self):
        """The customers' numbers the run has pulled so far, and the asks that brought none."""
        missed = f" (لم يرجع {self.phones_missed})" if self.phones_missed else ""
        return f"أرقام العملاء {self.phones_pulled}{missed}"

    def _item_errors_note(self):
        return f"فشل {sum(self.item_errors.values())} طلب ({describe_item_errors(self.item_errors)})"

    def final_failure(self):
        """The run's failure, with any requests that already failed before it."""
        return f"{self.failure} | {self._item_errors_note()}" if self.item_errors else self.failure

    def handle(self, *args, **options):
        self.TOKEN = self.TOKEN or get_key(DEALAPP_KEY)
        if not self.TOKEN:
            raise CommandError("مفتاح ديل أب غير محفوظ، أضفه من صفحة المزامنة")
        limit = options.get("limit")
        self.failure = None
        self.item_errors = Counter()
        self.pull_phones = settings.DEALAPP_PULL_PHONES and not options.get("no_phones")
        cities = selected_cities(DEALAPP)
        if not cities:
            self.stdout.write("ℹ️ لا توجد مدينة مختارة متاحة في ديل أب، لم يُسحب شيء.")
            return
        totals = Counter()
        failures = []
        for city in cities:
            self.city = city
            self.failure = None
            self.refusal = None
            self.item_errors = Counter()
            self.failed_ids = frozenset()
            started = timezone.now()
            progress = progress_for("requests", city)
            counts = asyncio.run(self.fetch_and_sync(cutoff=recent_cutoff(progress, started), limit=limit))
            totals.update(counts or {})
            if self.key_refused:
                mark_refused(DEALAPP_KEY)
            if self.failure:
                failures.append(f"{city.name}: {self.final_failure()}")
                # A refusal is the account's, so the next city would only be refused too.
                if self.refusal:
                    break
                continue
            # A try with --limit reads only part of the list, so it counts nothing against a request.
            may_move = limit is None and checkpoint_may_move(
                "requests", city, self.failed_ids, sum(self.item_errors.values()),
            )
            if self.item_errors:
                self.stdout.write(self.style.WARNING(
                    f"⚠️ {city.name}: {self._item_errors_note()}، {failed_items_ending(may_move)}"
                ))
                totals["failed"] += sum(self.item_errors.values())
            if may_move:
                SyncProgress.objects.filter(pk=progress.pk).update(checkpoint=started)
        if failures:
            raise CommandError(" | ".join(failures))
        self.stdout.write(self.style.SUCCESS(result_line(
            "طلبات ديل أب", f"جديد {totals['saved']}", f"محدّث {totals['updated']}", self._phones_part(),
            totals["failed"] and f"فشل {totals['failed']}",
        )))

    async def fetch_and_sync(self, cutoff, limit=None):
        """Pulls the city's requests and returns how many were new and how many updated."""
        total_saved   = 0
        total_updated = 0
        normal_page   = 1
        serious_page  = 1
        limit_reached = False

        self.stdout.write(f"📍 السحب من مدينة: {self.city.name}")

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            for _ in range(MAX_PAGES):
                self.stdout.write(f"📄 جاري سحب الصفحة {normal_page}...")
                data = await self.safe_fetch(client, normal_page, serious_page)

                if not data:
                    self.failure = REFUSAL_NOTES.get(self.refusal) or "فشل في جلب الطلبات من ديل أب"
                    break

                requests_list = data.get("data", [])
                if not requests_list:
                    self.stdout.write(self.style.WARNING("⚠️ لا توجد طلبات أخرى."))
                    break

                # الطلبات مرتبة من الأحدث، فأول صفحة كلها أقدم من المطلوب معناها خلصنا
                created_dates = [parse_api_datetime(i.get("createdAt")) for i in requests_list]
                if all(d is not None and d < cutoff for d in created_dates):
                    self.stdout.write("✅ وصلنا لطلبات أقدم من المطلوب.")
                    break

                for item, created_date in zip(requests_list, created_dates):
                    if created_date is not None and created_date < cutoff:
                        continue

                    ad_id = item.get("_id")
                    if not ad_id:
                        continue

                    try:
                        # حماية إضافية: تخطي أي طلب خارج المدينة المستهدفة قبل حفظ بيانات العميل
                        if not same_city((item.get("city") or {}).get("name_ar"), self.city.name):
                            continue

                        # ===== 1. بيانات العميل =====
                        client_info = item.get("client") or {}
                        if not client_info:
                            continue

                        name = str(client_info.get("name") or "عميل غير معروف").strip()

                        # ديل أب بيخفي رقم العميل (بيرجّع "0")، فمعرّف العميل هو اللي بيميّزه
                        client_id = str(client_info.get("id") or client_info.get("_id") or "").strip()
                        phone = normalize_phone(client_info.get("phone"))
                        if not phone and not client_id:
                            self.stdout.write(self.style.WARNING(f"⚠️ طلب {ad_id} بدون بيانات عميل، تم التخطي."))
                            continue

                        raw_purpose = item.get("purpose", "")
                        purpose_ar  = self.PURPOSE_MAP.get(raw_purpose, "")

                        lookup = {"phone": phone} if phone else {"external_id": client_id}
                        customer, is_new_customer = await Customer.objects.aget_or_create(
                            **lookup,
                            defaults={
                                'name':          name,
                                # A tenant for a request to rent; unsaid, the model's own default.
                                **seeker_kind(purpose_ar),
                                **({'external_id': client_id} if phone and client_id else {}),
                            },
                        )
                        # Same customer under another name: kept on their page beside the first.
                        if not is_new_customer and name != customer.name:
                            await sync_to_async(note_name)(customer, name, 'dealapp')
                        identity = client_identity(client_info)
                        if identity and customer.identity != identity:
                            customer.identity = identity
                            await customer.asave(update_fields=["identity"])

                        # ===== 2. نوع العقار =====
                        prop_type_data   = item.get("propertyType") or {}
                        property_type_ar = prop_type_data.get("propertyType_ar", "") or prop_type_data.get("name_ar", "")
                        request_title    = f"مطلوب {property_type_ar} {purpose_ar}".strip()

                        # ===== 3. المساحة =====
                        rq       = item.get("relatedQuestions") or {}
                        area_min = rq.get("minArea")
                        area_max = rq.get("maxArea")

                        if area_min and area_max and area_min != area_max:
                            area_str = f"{area_min} - {area_max} م²"
                        elif area_min or area_max:
                            area_str = f"{area_min or area_max} م²"
                        else:
                            area_str = ""

                        # ===== 4. السعر =====
                        price_type = item.get("priceType", "")
                        min_p      = item.get("minPrice") or 0
                        max_p      = item.get("maxPrice") or 0

                        if price_type == "MARKET" or (not min_p and not max_p):
                            price_display = "سعر السوق"
                            min_price_val = None
                            max_price_val = None
                        elif min_p and max_p and min_p != max_p:
                            price_display = f"{int(min_p):,} - {int(max_p):,} ريال"
                            min_price_val = min_p
                            max_price_val = max_p
                        else:
                            val           = min_p or max_p
                            price_display = f"{int(val):,} ريال"
                            min_price_val = val
                            max_price_val = val

                        # ===== 5. الأحياء والرابط =====
                        districts      = item.get("districts") or []
                        district_names = " - ".join([
                            d.get("name_ar", "") for d in districts
                            if isinstance(d, dict) and d.get("name_ar")
                        ])
                        link = f"https://dealapp.sa/ar/request-details/{ad_id}"

                        # ===== 6. الحفظ =====
                        # Written only where it differs from what is stored: a request seen
                        # again unchanged is not sent back to the matching queue.
                        saved = await asave_synced(
                            PropertyRequest, {"external_id": ad_id},
                            {
                                'customer':      customer,
                                'title':         request_title,
                                'property_type': property_type_ar,
                                'purpose':       purpose_ar,
                                'city':          (item.get("city") or {}).get("name_ar", ""),
                                'district':      district_names,
                                'area':          area_str,
                                'price_display': price_display,
                                'min_price':     min_price_val,
                                'max_price':     max_price_val,
                                'link':          link,
                                'region':        region_of(self.city.name),
                                'is_agency_request': False,
                                **request_details(item),
                            },
                        )
                        obj, created = saved.row, saved.created

                        # What the note says plainly, where neither it nor the staff said before.
                        wishes = {
                            field: value for field, value in wishes_from_note(obj.customer_note).items()
                            if getattr(obj, field) is None
                        }
                        if wishes:
                            for field, value in wishes.items():
                                setattr(obj, field, value)
                            await obj.asave(update_fields=list(wishes))

                        await self.pull_phone(client, customer, item)

                        if created:
                            total_saved += 1
                            self.stdout.write(self.style.SUCCESS(f"🆕 [حفظ] {request_title} | {name} | {price_display}"))
                        else:
                            total_updated += 1
                            self.stdout.write(self.style.WARNING(f"🟡 [تحديث] {request_title}"))

                        if limit is not None and (total_saved + total_updated) >= limit:
                            self.stdout.write(self.style.SUCCESS(f"🎯 وصلنا للحد الأقصى المطلوب ({limit})."))
                            limit_reached = True
                            break

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"❌ خطأ في الطلب {ad_id}: {e}"))
                        self.item_errors[error_kind(e)] += 1
                        self.failed_ids = self.failed_ids | {ad_id}

                if limit_reached:
                    break

                if not data.get("hasNextNormalPage"):
                    self.stdout.write("✅ وصلنا لآخر صفحة.")
                    break

                normal_page  = data.get("nextNormalPage", normal_page + 1)
                serious_page += 1
                await human_delay(8.0, 15.0)

        self.stdout.write(self.style.SUCCESS(
            result_line(self.city.name, f"جديد {total_saved}", f"محدّث {total_updated}", self._phones_part())
        ))
        return {"saved": total_saved, "updated": total_updated}

    async def safe_fetch(self, client, normal_page, serious_page, retry=0):
        url     = "https://api.dealapp.sa/production/request"
        params  = {
            "limit":       10,
            "mixRequests": "true",
            "normalPage":  normal_page,
            "seriousPage": serious_page,
            "city":        self.city.dealapp_id,
        }
        headers = get_random_headers(self.TOKEN)

        await asyncio.sleep(random.uniform(1.5, 3.5))

        try:
            resp = await client.get(url, params=params, headers=headers)

            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 429 and retry < 5:
                base_wait = (2 ** retry) * 3
                jitter    = random.uniform(1.0, 4.0)
                wait_time = base_wait + jitter

                retry_after = resp.headers.get("Retry-After")
                if retry_after:
                    try:
                        wait_time = max(wait_time, float(retry_after))
                    except ValueError:
                        pass

                self.stdout.write(self.style.WARNING(
                    f"⏳ Rate limit — انتظار {wait_time:.1f}s (محاولة {retry+1}/5)..."
                ))
                await asyncio.sleep(wait_time)
                return await self.safe_fetch(client, normal_page, serious_page, retry + 1)

            # DealApp's servers sometimes fail about half the calls for hours (out of memory);
            # a few more tries, a little apart, get the page through.
            if resp.status_code in (500, 502, 503, 504) and retry < 4:
                wait = random.uniform(8.0, 15.0)
                self.stdout.write(self.style.WARNING(
                    f"🔁 ديل أب رجّع {resp.status_code} — إعادة المحاولة بعد {wait:.0f}s (محاولة {retry+1}/4)..."
                ))
                await asyncio.sleep(wait)
                return await self.safe_fetch(client, normal_page, serious_page, retry + 1)

            if resp.status_code in (401, 403):
                # A 403 is the key only when the key itself has run out; otherwise it is the
                # account's review or its view limit, and a new key would change nothing.
                self.refusal = dealapp_refusal(resp, self.TOKEN)
                self.stdout.write(self.style.ERROR(f"🔒 {resp.status_code} — {REFUSAL_NOTES[self.refusal]}"))
                self.key_refused = self.refusal == KEY_REFUSED
                return None

            self.stdout.write(self.style.ERROR(
                f"🚫 API Error: {resp.status_code} — {resp.text[:150]}"
            ))
            return None

        except httpx.TimeoutException:
            if retry < 3:
                wait = random.uniform(5.0, 10.0)
                self.stdout.write(self.style.WARNING(f"⏱️ Timeout — إعادة المحاولة بعد {wait:.1f}s..."))
                await asyncio.sleep(wait)
                return await self.safe_fetch(client, normal_page, serious_page, retry + 1)
            self.stdout.write(self.style.ERROR("⏱️ Timeout متكرر، إيقاف."))
            return None

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"🌐 Connection Error: {e}"))
            return None