"""Runs the sync commands for both the employee panel and the background scheduler."""
import logging
import time
from collections import namedtuple
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from pathlib import Path

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import DatabaseError, IntegrityError, connection, models, transaction
from django.db.models import Q
from django.utils import timezone

from .models import Property, PropertyRequest, SyncState, budget_display, canonical_property_type

logger = logging.getLogger(__name__)

TASK_COMMANDS = {
    "ads": "sync_ads",
    "requests": "sync_requests",
    "aqar": "sync_ads_aqar",
    "marketing": "sync_dealapp_marketing",
    "haraj": "sync_haraj",
    "wasalt": "sync_wasalt",
    "propertyfinder": "sync_propertyfinder",
}

# These run in the background only, so they have no button in the panel.
ALL_COMMANDS = {
    **TASK_COMMANDS, "check_listings": "check_listings", "backup_data": "backup_data",
    "haraj_phones": "pull_haraj_phones",
    # After the requests sync, which asks for the numbers of the requests that just arrived.
    "dealapp_phones": "pull_dealapp_phones",
    # Called every hour, pulls about once a month (see the command).
    "indicator_prices": "sync_indicator_prices",
    # After every source's sync, so the hour's new adverts are compared with each other too.
    "duplicates": "mark_duplicates",
    # Last in the queue: the hour's new photos are in by the time it looks for them.
    "clean_images": "clean_images",
}

LOOKBACK = timedelta(days=30)
# Re-read a little before the last checkpoint so nothing published mid-run is missed.
OVERLAP = timedelta(hours=1)
# A run marked "running" for this long belongs to a process that died.
STALE_RUN = timedelta(hours=24)


def result_line(subject, *parts) -> str:
    """The line a run ends with. The sync page keeps a run's last line as its result and an
    employee reads it there, so it says in plain words what was pulled and each number of it,
    e.g. "إعلانات ديل أب: جديد 7، محدّث 66". A part that is empty is left out."""
    said = "، ".join(part for part in parts if part)
    return f"{subject}: {said}" if said else subject


def failed_part(errors) -> str:
    """The part of a result line for the items that failed, or "" when none did."""
    return f"فشل {sum(errors.values())} ({describe_item_errors(errors)})" if errors else ""


def describe_item_errors(errors) -> str:
    """e.g. "HTTP 429: 100، ValueError: 5": what went wrong, most common first."""
    return "، ".join(f"{kind}: {count}" for kind, count in errors.most_common())


def error_kind(error) -> str:
    """How one failed item is counted. Database errors keep their short message, such as
    "database is locked", because the type alone doesn't say what to fix; SQLite's
    messages name tables and columns, never the values being saved."""
    if isinstance(error, DatabaseError):
        return f"{type(error).__name__} ({str(error)[:60]})"
    return type(error).__name__


def recent_cutoff(state, now):
    return state.checkpoint - OVERLAP if state.checkpoint else now - LOOKBACK


def parse_api_datetime(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt_timezone.utc)


def source_datetime(value):
    """A source's date as an aware datetime: DealApp sends ISO text, Aqar Unix seconds."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if value <= 0:
            return None
        try:
            return datetime.fromtimestamp(value, tz=dt_timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    return parse_api_datetime(value)


# What a sync's save came to: the row, whether it is new, and for a row seen again each field
# it wrote with the value that was there before.
Saved = namedtuple("Saved", "row created changed")
# What Property.save() builds a blank title from: a blank title is rebuilt only when one of these moved.
TITLE_PARTS = {"property_type", "purpose", "district", "city"}


def _as_stored(row, name, value, fields):
    """The value as the model would keep it, so a listing seen again compares equal to itself."""
    field = row._meta.get_field(name)
    if isinstance(field, models.ForeignKey):
        return getattr(value, "pk", value)
    if name == "property_type":
        return canonical_property_type(value)
    if name == "is_active" and getattr(row, "hidden_by_staff", False):
        return False  # save() keeps what an employee removed out, whatever the source says.
    if name == "price_display" and isinstance(row, PropertyRequest):
        # PropertyRequest.save() writes the budget's own text over whatever the sync sent.
        return budget_display(fields.get("min_price", row.min_price), fields.get("max_price", row.max_price)) or value
    if value is None:
        return None
    try:
        value = field.to_python(value)
    except ValidationError:
        return value  # Not what the field takes: let the save say so, as it did before.
    if isinstance(field, models.DecimalField) and isinstance(value, Decimal):
        return value.quantize(Decimal(1).scaleb(-field.decimal_places))
    return value


def _stored(row, name):
    field = row._meta.get_field(name)
    return getattr(row, field.attname)


def _kept_by_staff(row):
    """The fields a sync leaves alone on this row, as the models' own save() works them out."""
    kept = set(getattr(row, "staff_edited_fields", None) or ())
    if isinstance(row, PropertyRequest):
        if kept & {"min_price", "max_price"}:
            kept.add("price_display")
        if kept & {"property_type", "purpose"}:
            kept |= {"title", "request_type"}
    return kept


def save_synced(model, lookup, fields, create_fields=None, create=True):
    """Saves what a source sent for one row, writing only the fields whose value really differs
    from what is stored. A listing seen again unchanged is not written at all, so it isn't sent
    back to the matching queue (the save signal queues any save that names a matching field).
    What an employee corrected by hand is never compared: it stays as they left it.

    `create_fields` are used instead of `fields` for a row that isn't there yet; with
    `create=False` a missing row is left missing and None comes back."""
    row = model.objects.filter(**lookup).first()
    if row is None:
        if not create:
            return None
        try:
            with transaction.atomic():
                return Saved(model.objects.create(**{**lookup, **(create_fields or fields)}), True, {})
        except IntegrityError:
            # Another sync saved the same row a moment ago: carry on as an update of it.
            row = model.objects.filter(**lookup).first()
            if row is None:
                raise
    edited = _kept_by_staff(row)
    changed = {}
    for name, value in fields.items():
        # A blank title asks Property.save() to build one; that is settled after the rest.
        builds_title = name == "title" and model is Property and not str(value or "").strip()
        if name in edited or builds_title:
            continue
        before = _stored(row, name)
        if before != _as_stored(row, name, value, fields):
            setattr(row, name, value)
            changed[name] = before
    if model is Property and "title" in fields and not str(fields["title"] or "").strip() and "title" not in edited:
        if TITLE_PARTS & set(changed):
            changed["title"] = row.title
            row.title = ""
    if changed:
        row.save(update_fields=list(changed))
    return Saved(row, False, changed)


asave_synced = sync_to_async(save_synced)


def price_change_note(saved):
    """The line a run writes when a listing seen again came with another price. With each
    run's output kept in its log file, these lines are the record of how prices moved."""
    before = saved.changed.get("price_display")
    return f"   💰 تغيّر السعر ({saved.row.external_id}): {before or '—'} ← {saved.row.price_display or '—'}"


# An item that fails every cycle would hold its city's checkpoint for ever, and each cycle would
# read a longer window again. After this many cycles in a row, and this long, the checkpoint
# moves past it. The counts live in the cache: a restart only starts the count again.
SKIP_AFTER_FAILED_CYCLES = 3
SKIP_AFTER = timedelta(hours=2)
FAILED_ITEMS_KEPT_SECONDS = 7 * 24 * 60 * 60


def checkpoint_may_move(task, city, failed_ids, failures=None):
    """Whether a city's checkpoint may move after a run in which these items failed: yes when
    none did, or when every one of them has now failed cycle after cycle (see above).
    `failures` is how many failures the run counted: more of them than there are named items
    means some failure can't be followed from cycle to cycle, and the checkpoint stays."""
    failed_ids = {str(item) for item in failed_ids}
    if failures is not None and failures > len(failed_ids):
        return False
    key = f"sync-failed-items:{task}:{city.pk}"
    now = time.time()
    before = cache.get(key) or {}
    counts = {}
    for item in failed_ids:
        cycles, first_failed = before.get(item, (0, now))
        counts[item] = (cycles + 1, first_failed)
    if counts:
        cache.set(key, counts, FAILED_ITEMS_KEPT_SECONDS)
    elif before:
        cache.delete(key)
    return all(
        cycles >= SKIP_AFTER_FAILED_CYCLES and now - first_failed >= SKIP_AFTER.total_seconds()
        for cycles, first_failed in counts.values()
    )


def failed_items_ending(may_move):
    """How a run's line about its failed items ends, for the panel."""
    if may_move:
        return f"وقد فشلت {SKIP_AFTER_FAILED_CYCLES} دورات متتالية، فتحركت نقطة التقدم بدونها."
    return "وسيُعاد فحصها في التشغيل التالي."


def claim_task(task):
    """Atomically mark a task as running. False means it's already running somewhere."""
    now = timezone.now()
    SyncState.objects.get_or_create(task=task)
    claimed = (
        SyncState.objects.filter(task=task)
        .filter(~Q(status=SyncState.RUNNING) | Q(last_started_at__lt=now - STALE_RUN))
        .update(status=SyncState.RUNNING, last_started_at=now, last_message="")
    )
    return claimed == 1


def reset_interrupted_tasks():
    SyncState.objects.filter(status=SyncState.RUNNING).update(
        status=SyncState.FAILED,
        last_message="انقطع التشغيل قبل اكتماله وسيكمل في الدورة التالية",
    )


# Every run's whole output, one file per task, next to manage.py. The panel keeps only a run's
# last line, and the rest went to a minimised window. Not while the tests run.
RUN_LOG_FOLDER = None if settings.TESTING else Path(settings.BASE_DIR) / "logs" / "sync"
# A file that grew past this starts again, with the one before it kept beside it as ".1".
RUN_LOG_MAX_BYTES = 2 * 1024 * 1024


def open_run_log(task):
    """The task's log file, opened to add this run to it, or None when it can't be written:
    a log that won't open must never stop a sync."""
    if RUN_LOG_FOLDER is None:
        return None
    try:
        folder = Path(RUN_LOG_FOLDER)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{task}.log"
        if path.exists() and path.stat().st_size > RUN_LOG_MAX_BYTES:
            path.replace(folder / f"{task}.log.1")
        return open(path, "a", encoding="utf-8")
    except OSError:
        logger.exception("Could not open the run log of sync task %s", task)
        return None


class _LastLineWriter:
    """Passes output through while remembering the last line for the status panel, and adds
    every line to the task's log file when there is one."""

    def __init__(self, inner=None, log=None):
        self.inner = inner
        self.log = log
        self.last_line = ""

    def write(self, data):
        for line in str(data).splitlines():
            if line.strip():
                self.last_line = line.strip()
        if self.inner is not None:
            self.inner.write(data)
        self.note(data)

    def note(self, data):
        """Into the log file only."""
        if self.log is None:
            return
        try:
            self.log.write(str(data))
            self.log.flush()
        except (OSError, ValueError):
            self.log = None  # The disk is full or the file is gone: the run goes on without it.

    def flush(self):
        pass


STATE_WRITE_TRIES = 5
STATE_WRITE_WAIT_SECONDS = 3


def _write_state(task, **fields):
    """Record how a run ended. Tried again when the database is busy: a run left marked
    "running" is refused every cycle until STALE_RUN passes, a day without that source."""
    for attempt in range(STATE_WRITE_TRIES):
        try:
            SyncState.objects.filter(task=task).update(**fields)
            return
        except DatabaseError:
            connection.close()
            if attempt == STATE_WRITE_TRIES - 1:
                logger.exception("Could not record how sync task %s ended", task)
                return
            time.sleep(STATE_WRITE_WAIT_SECONDS)


def run_claimed_task(task, stdout=None, **options):
    """Run a task that claim_task() already claimed, always releasing the claim."""
    log = open_run_log(task)
    writer = _LastLineWriter(stdout, log)
    writer.note(f"\n===== {timezone.localtime():%Y-%m-%d %H:%M:%S} بدأ {task} =====\n")
    try:
        call_command(ALL_COMMANDS[task], stdout=writer, stderr=writer, **options)
    except Exception as exc:
        logger.exception("Sync task %s failed", task)
        writer.write(f"❌ فشلت المهمة: {exc}\n")
        _write_state(task, status=SyncState.FAILED, last_finished_at=timezone.now(), last_message=str(exc)[:500])
    else:
        now = timezone.now()
        _write_state(
            task, status=SyncState.SUCCESS, last_finished_at=now, last_success_at=now,
            last_message=writer.last_line[:500],
        )
    finally:
        writer.note(f"===== {timezone.localtime():%Y-%m-%d %H:%M:%S} انتهى {task} =====\n")
        if log is not None:
            log.close()
        connection.close()
