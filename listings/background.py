"""Keeps data fresh while the platform is running: hourly sync, continuous matching."""
import logging
import os
import sys
import threading
import time
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections

logger = logging.getLogger(__name__)

SYNC_INTERVAL_SECONDS = 60 * 60
MATCH_INTERVAL_SECONDS = 60
STARTUP_DELAY_SECONDS = 5
DIGEST_INTERVAL_SECONDS = 60 * 60

# Held for the life of the process, so only one process runs the scheduler.
_lock_file = None


def _should_start():
    if not settings.BACKGROUND_SYNC_ENABLED:
        return False
    if "runserver" in sys.argv:
        # The autoreloader runs the real server in a child process with RUN_MAIN set.
        return os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv
    return "gunicorn" in Path(sys.argv[0]).name


def acquire_lock():
    global _lock_file
    handle = open(Path(settings.BASE_DIR) / ".background_sync.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    _lock_file = handle
    return True


# These take most of an hour, nearly all of it waiting on their source, so each keeps a thread
# of its own and the rest don't queue behind it.
LONG_TASKS = ("check_listings", "marketing")
# Before anything else writes, so the day's copy is of the data as the last cycle left it.
FIRST_IN_QUEUE = "backup_data"
_queue_thread = None


def _run_queue(tasks):
    """The short tasks, one after another. SQLite takes one writer at a time: a dozen syncs
    starting together spent the cycle waiting on each other and lost items to "database is
    locked". Each is claimed only when its turn comes, so the panel shows it waiting, not running."""
    from .sync_runner import claim_task, run_claimed_task

    for task in tasks:
        if claim_task(task):
            run_claimed_task(task)


def start_sync_cycle():
    """Start every task that isn't already running: the long ones each in their own thread,
    the short ones in one queue."""
    from .sync_runner import ALL_COMMANDS, claim_task, run_claimed_task

    global _queue_thread
    for task in LONG_TASKS:
        if task in ALL_COMMANDS and claim_task(task):
            threading.Thread(target=run_claimed_task, args=(task,), daemon=True).start()
    if _queue_thread and _queue_thread.is_alive():
        return  # The last cycle's queue is still going; its tasks keep their turn.
    short = sorted((task for task in ALL_COMMANDS if task not in LONG_TASKS), key=lambda task: task != FIRST_IN_QUEUE)
    _queue_thread = threading.Thread(target=_run_queue, args=(short,), name="sync-queue", daemon=True)
    _queue_thread.start()


def run_matching_pass():
    from .matcher import run_pending_matches

    run_pending_matches()


def run_forever():
    from .alerts import send_match_digest
    from .sync_runner import reset_interrupted_tasks

    next_sync = 0.0
    next_digest = 0.0
    interrupted_reset = False
    # This thread starts inside AppConfig.ready(): let Django finish loading first.
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        close_old_connections()
        try:
            if not interrupted_reset:
                reset_interrupted_tasks()
                interrupted_reset = True
            if time.monotonic() >= next_sync:
                start_sync_cycle()
                # Only after it worked, so a locked database retries next pass, not next hour.
                next_sync = time.monotonic() + SYNC_INTERVAL_SECONDS
            run_matching_pass()
            if time.monotonic() >= next_digest:
                send_match_digest()
                next_digest = time.monotonic() + DIGEST_INTERVAL_SECONDS
        except Exception:
            # A locked database or a network hiccup must not end the scheduler.
            logger.exception("Background sync pass failed")
        time.sleep(MATCH_INTERVAL_SECONDS)


def start_if_needed():
    if _should_start() and acquire_lock():
        threading.Thread(target=run_forever, name="background-sync", daemon=True).start()
