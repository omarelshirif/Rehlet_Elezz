"""Finds listings that ended at their source.

Not appearing in a sync proves nothing: DealApp only lists about 450 ads and the
Aqar scan only covers the last 30 days. So each listing is asked about directly,
and only an explicit "not found" from the source ends it. Errors, rate limits and
DealApp's 403 ("forbidden") leave the listing alone.

Wasalt is asked only whether a listing's page is still there (a HEAD, so no page is
downloaded), a few at a time. Haraj has no way to ask and Property Finder refuses us on a
listing's own page, so those two syncs end their own listings.
"""
import threading
import time
from datetime import timedelta

import httpx
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone

from listings.management.commands.sync_ads import listing_date
from listings.management.commands.sync_ads_aqar import AQAR_USER_AGENT, GRAPHQL_URL, aqar_listing_date
from listings.management.commands.sync_requests import client_identity, request_details
from listings.customers import reachable_q
from listings.maps import aqar_location, dealapp_location
from listings.matcher import MIN_VISIBLE_SCORE, _chunks
from listings.models import Customer, Property, PropertyMatch, PropertyRequest
from listings.source_keys import DEALAPP, get_key
from listings.sync_runner import result_line
from listings.wasalt import USER_AGENT as WASALT_USER_AGENT

AQAR_NOT_FOUND = "الإعلان غير موجود"
AQAR_QUERY = "query($id: Int!) { Listing { get(id: $id) { id create_time published_at location { lat lng } } } }"
DEALAPP_AD_URL = "https://api.dealapp.sa/production/ad/{}"
DEALAPP_REQUEST_URL = "https://api.dealapp.sa/production/request/{}"
CLOSED_REQUEST_STATUSES = ("CLOSED", "EXPIRED", "CANCEL", "DELETE", "REJECT")

ENDED, LIVE, UNKNOWN, STOP = "ended", "live", "unknown", "stop"

RECHECK_AFTER = timedelta(days=1)
# A row whose answer can't be read is not stamped, so it stayed at the head of the queue and
# was asked about again every hour while the rows behind it waited. It now sits out for a
# while, longer each time in a row: by how many unreadable answers it has given.
UNKNOWN_WAITS = (timedelta(hours=6), timedelta(hours=12), timedelta(days=1), timedelta(days=2))
# More of a batch than this unreadable and it is the source that is down, not the rows.
MAX_UNKNOWN_SHARE = 0.5
MOST_ROWS_SITTING_OUT = 5000
# If most of a batch looks ended, the source changed and not the listings.
MAX_ENDED_SHARE = 0.8
MIN_BATCH_FOR_SHARE_CHECK = 10


class Command(BaseCommand):
    help = "يفحص الإعلانات المسحوبة ويخفي ما انتهى منها عند المصدر"

    # DealApp limits ad views per minute and the ads sync shares that limit. `minutes` is the
    # longest a source is asked in one run: the whole run has to end inside the hour, or the
    # next hour's run finds it still going and the check happens half as often.
    SOURCES = {
        "aqar": {"model": Property, "regex": r"^[0-9]+$", "batch": 900, "delay": 2.0, "minutes": 42},
        "wasalt": {"model": Property, "regex": r"^wasalt-[0-9]+$", "batch": 40, "delay": 5.0, "minutes": 6},
        "dealapp": {"model": Property, "regex": r"^[0-9a-f]{24}$", "batch": 60, "delay": 20.0, "minutes": 24},
        "dealapp_requests": {"model": PropertyRequest, "regex": r"^[0-9a-f]{24}$", "batch": 60, "delay": 20.0, "minutes": 24},
    }
    # What each is called on the sync page.
    LABELS = {"aqar": "عقار", "wasalt": "وصلت", "dealapp": "إعلانات ديل أب", "dealapp_requests": "طلبات ديل أب"}
    # This much of a batch goes to listings that could be sent to a customer today (see _batch).
    SENDABLE_SHARE = 2 / 3

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Dates the source sent while being asked whether a listing is still up. Older
        # listings were saved before the date was kept, and this fills it without new requests.
        self.found_details = {}
        # What each source's batch came to, for the run's last line.
        self.checked_notes = {}

    def handle(self, *args, **options):
        """Aqar and Wasalt in one thread, DealApp in another: they are different sites, each
        with its own pace, and one after the other they took more than the hour between runs."""
        problems = []
        chains = [threading.Thread(target=self._run, args=(chain, problems)) for chain in (self._aqar_and_wasalt, self._dealapp)]
        for chain in chains:
            chain.start()
        for chain in chains:
            chain.join()
        # The two threads end in no set order, so the run's result is written here, once.
        summary = result_line("فحص الإعلانات عند مصادرها", *(self.checked_notes.get(source) for source in self.SOURCES))
        if problems:
            raise CommandError(" | ".join([*problems, summary]))
        self.stdout.write(summary)

    def _run(self, chain, problems):
        try:
            chain(problems)
        except Exception as error:  # A thread's error would otherwise be lost with the thread.
            problems.append(f"{type(error).__name__}: {error}"[:200])
        finally:
            connection.close()

    def _check(self, source, check, problems):
        """One source's batch. What goes wrong with it is reported when the run ends, so it
        doesn't keep the sources after it from being checked."""
        try:
            self._check_source(source, check)
        except CommandError as error:
            problems.append(str(error))

    def _aqar_and_wasalt(self, problems):
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            self._check("aqar", lambda ext_id: self._check_aqar(client, ext_id), problems)
            self._check("wasalt", lambda ext_id: self._check_wasalt(client, ext_id), problems)

    def _dealapp(self, problems):
        token = get_key(DEALAPP)
        if not token:
            self.stdout.write(self.style.WARNING("مفتاح ديل أب غير محفوظ، تم تخطي ديل أب."))
            return
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            self._check("dealapp", lambda ext_id: self._check_dealapp(client, token, ext_id), problems)
            self._check(
                "dealapp_requests", lambda ext_id: self._check_dealapp_request(client, token, ext_id), problems,
            )

    def _batch(self, source):
        """The rows to ask about now, the longest unchecked first. Most of a batch of listings
        goes to the ones matched to an open request whose customer has a number: those are
        what an employee sends, and an ended one must not be among them."""
        config = self.SOURCES[source]
        model = config.get("model", Property)
        due = timezone.now() - RECHECK_AFTER
        rows = model.objects.filter(external_id__regex=config["regex"], is_active=True)
        if model is Property:
            # Owners' and brokers' listings aren't public ads: sync_dealapp_marketing ends them.
            rows = rows.filter(is_agency_property=False, listing_kind=Property.AD)
        rows = rows.exclude(source_checked_at__gte=due).order_by(F("source_checked_at").asc(nulls_first=True))
        size = config["batch"]
        sitting_out = set(self._sitting_out(source, model))

        def head(queryset, count):
            """The first `count` rows that aren't sitting out. They are at the head of the
            queue, so that many more are read and they are stepped over."""
            pairs = queryset.values_list("id", "external_id")[:count + len(sitting_out)]
            return [pair for pair in pairs if pair[0] not in sitting_out][:count]

        if model is not Property:
            return head(rows, size)
        sendable = Exists(PropertyMatch.objects.filter(
            property=OuterRef("pk"), match_score__gte=MIN_VISIBLE_SCORE, request__is_active=True,
        ).filter(reachable_q("request__customer__")))
        first = head(rows.filter(sendable), round(size * self.SENDABLE_SHARE))
        # The rest of the batch is the longest unchecked of all, so no listing waits for ever.
        return first + head(rows.exclude(id__in=[pk for pk, _ in first]), size - len(first))

    @staticmethod
    def _unknown_key(source):
        return f"check-listings-unknown:{source}"

    @staticmethod
    def _born(model, ids):
        """When each row was saved first, which tells a row from another that later took its id."""
        return {pk: created.timestamp() for pk, created in model.objects.filter(pk__in=ids).values_list("pk", "created_at")}

    def _unreadable(self, source, model):
        """{row id: (unreadable answers in a row, when it may be asked again, when the row was
        saved first)} for every row whose last answer couldn't be read. Kept in the cache: a
        restart only asks them once more."""
        noted = cache.get(self._unknown_key(source)) or {}
        born = self._born(model, noted) if noted else {}
        return {pk: entry for pk, entry in noted.items() if born.get(pk) == entry[2]}

    def _sitting_out(self, source, model):
        """Those of them whose wait isn't over yet."""
        now = time.time()
        return {pk: entry for pk, entry in self._unreadable(source, model).items() if entry[1] > now}

    def _note_unknown(self, source, model, results):
        """Rows that gave an answer are back in the queue's normal order; rows that gave none
        sit out, unless most of the batch gave none."""
        kept = self._unreadable(source, model)
        unknown = [pk for pk, result in results.items() if result == UNKNOWN]
        for pk in results:
            if pk not in unknown:
                kept.pop(pk, None)
        if unknown and len(unknown) <= len(results) * MAX_UNKNOWN_SHARE:
            now = time.time()
            for pk, born in self._born(model, unknown).items():
                times = kept.get(pk, (0,))[0] + 1
                wait = UNKNOWN_WAITS[min(times, len(UNKNOWN_WAITS)) - 1]
                kept[pk] = (times, now + wait.total_seconds(), born)
            # The soonest to come back are dropped first if the list ever grows this long.
            for pk in sorted(kept, key=lambda row: kept[row][1])[:max(0, len(kept) - MOST_ROWS_SITTING_OUT)]:
                del kept[pk]
        cache.set(self._unknown_key(source), kept, UNKNOWN_WAITS[-1].total_seconds() * 2)

    def _check_source(self, source, check):
        results = {}
        checked = {}
        config = self.SOURCES[source]
        stop_at = time.monotonic() + config["minutes"] * 60 if config.get("minutes") else None
        for pk, external_id in self._batch(source):
            if stop_at and time.monotonic() > stop_at:
                break  # The rest keep their place for the next run.
            checked[pk] = external_id
            result = check(external_id)
            if result == STOP:
                self.stdout.write(self.style.WARNING(f"⏸️ {self.LABELS[source]}: بلغنا حد الطلبات، والباقي في الدورة التالية."))
                break
            results[pk] = result
            time.sleep(config["delay"])

        self._note_unknown(source, config.get("model", Property), results)
        ended = [pk for pk, result in results.items() if result == ENDED]
        answered = [pk for pk, result in results.items() if result != UNKNOWN]
        if len(answered) >= MIN_BATCH_FOR_SHARE_CHECK and len(ended) / len(answered) > MAX_ENDED_SHARE:
            for external_id in checked.values():
                self.found_details.pop(external_id, None)
            raise CommandError(
                f"{self.LABELS[source]}: بدا {len(ended)} من {len(answered)} منتهيًا، فتُجوهلت النتيجة لأن النسبة غير طبيعية"
            )

        now = timezone.now()
        model = config.get("model", Property)
        for chunk in _chunks(answered):
            model.objects.filter(id__in=chunk).update(source_checked_at=now)
        # update() skips signals, so queue the rows for matching here.
        for chunk in _chunks(ended):
            model.objects.filter(id__in=chunk).update(is_active=False, source_ended_at=now, matched_at=None)
        for pk, external_id in checked.items():
            # Taken out as they are used: the two threads share this, each with its own ids.
            details = dict(self.found_details.pop(external_id, None) or {})
            # Only into an empty field: a link an employee put in stays.
            location = details.pop("location_url", None)
            if details:
                model.objects.filter(id=pk).update(**details)
            if location:
                model.objects.filter(Q(location_url__isnull=True) | Q(location_url=""), id=pk).update(location_url=location)
        unreadable = len(results) - len(answered)
        self.checked_notes[source] = (
            f"{self.LABELS[source]} فُحص {len(answered)} وانتهى {len(ended)}"
            + (f" وبلا إجابة مقروءة {unreadable}" if unreadable else "")
        )
        self.stdout.write(self.checked_notes[source])

    def _check_aqar(self, client, external_id):
        try:
            response = client.post(
                GRAPHQL_URL,
                json={"query": AQAR_QUERY, "variables": {"id": int(external_id)}},
                headers={"user-agent": AQAR_USER_AGENT, "accept": "application/json"},
            )
            if response.status_code == 429:
                return STOP
            if response.status_code != 200:
                return UNKNOWN
            body = response.json()
        except (httpx.HTTPError, ValueError):
            return UNKNOWN
        if any(error.get("message") == AQAR_NOT_FOUND for error in body.get("errors") or []):
            return ENDED
        listing = ((body.get("data") or {}).get("Listing") or {}).get("get")
        if not listing:
            return UNKNOWN
        self.found_details[external_id] = {**aqar_listing_date(listing), **aqar_location(listing)}
        return LIVE

    def _check_wasalt(self, client, external_id):
        """Wasalt answers 404 for a listing that is gone and 200 for one that is up."""
        link = Property.objects.filter(external_id=external_id).values_list("link", flat=True).first()
        if not link:
            return UNKNOWN
        try:
            response = client.head(link, headers={"user-agent": WASALT_USER_AGENT})
        except httpx.HTTPError:
            return UNKNOWN
        if response.status_code in (401, 403, 429):
            return STOP
        if response.status_code in (404, 410):
            return ENDED
        return LIVE if response.status_code == 200 else UNKNOWN

    def _check_dealapp(self, client, token, external_id):
        try:
            response = client.get(
                DEALAPP_AD_URL.format(external_id),
                headers={"authorization": f"Bearer {token}", "accept": "application/json"},
            )
            if response.status_code == 429:
                return STOP
            if response.status_code == 410:
                return ENDED
            if response.status_code != 200:
                return UNKNOWN
            ad = response.json().get("data") or {}
        except (httpx.HTTPError, ValueError, AttributeError):
            return UNKNOWN
        if ad.get("published") is False:
            return ENDED
        self.found_details[external_id] = {**listing_date(ad), **dealapp_location(ad)}
        return LIVE

    def _check_dealapp_request(self, client, token, external_id):
        try:
            response = client.get(
                DEALAPP_REQUEST_URL.format(external_id),
                headers={"authorization": f"Bearer {token}", "accept": "application/json"},
            )
            if response.status_code == 429:
                return STOP
            if response.status_code == 410:
                return ENDED
            if response.status_code != 200:
                return UNKNOWN
            request_data = response.json().get("data") or {}
        except (httpx.HTTPError, ValueError, AttributeError):
            return UNKNOWN
        # Whether the customer is an owner or a broker is only on this page, not in the request list.
        identity = client_identity(request_data.get("client") or {}) if isinstance(request_data, dict) else ""
        if identity:
            Customer.objects.filter(requests__external_id=external_id).exclude(identity=identity).update(identity=identity)
        status = str(request_data.get("status") or "").upper()
        if status.startswith(CLOSED_REQUEST_STATUSES):
            return ENDED
        if not status:
            return UNKNOWN
        self.found_details[external_id] = request_details(request_data)
        return LIVE
