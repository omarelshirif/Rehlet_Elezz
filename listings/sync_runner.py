"""Runs the sync commands for both the employee panel and the background scheduler."""
import logging
from datetime import datetime, timedelta, timezone as dt_timezone

from django.core.management import call_command
from django.db import DatabaseError, connection
from django.db.models import Q
from django.utils import timezone

from .models import SyncState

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
    # Last in the queue: the hour's new photos are in by the time it looks for them.
    "clean_images": "clean_images",
}

LOOKBACK = timedelta(days=30)
# Re-read a little before the last checkpoint so nothing published mid-run is missed.
OVERLAP = timedelta(hours=1)
# A run marked "running" for this long belongs to a process that died.
STALE_RUN = timedelta(hours=24)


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


class _LastLineWriter:
    """Passes output through while remembering the last line for the status panel."""

    def __init__(self, inner=None):
        self.inner = inner
        self.last_line = ""

    def write(self, data):
        for line in str(data).splitlines():
            if line.strip():
                self.last_line = line.strip()
        if self.inner is not None:
            self.inner.write(data)

    def flush(self):
        pass


def run_claimed_task(task, stdout=None, **options):
    """Run a task that claim_task() already claimed, always releasing the claim."""
    writer = _LastLineWriter(stdout)
    try:
        call_command(ALL_COMMANDS[task], stdout=writer, stderr=writer, **options)
    except Exception as exc:
        logger.exception("Sync task %s failed", task)
        writer.write(f"❌ فشلت المهمة: {exc}\n")
        SyncState.objects.filter(task=task).update(
            status=SyncState.FAILED,
            last_finished_at=timezone.now(),
            last_message=str(exc)[:500],
        )
    else:
        now = timezone.now()
        SyncState.objects.filter(task=task).update(
            status=SyncState.SUCCESS,
            last_finished_at=now,
            last_success_at=now,
            last_message=writer.last_line[:500],
        )
    finally:
        connection.close()
