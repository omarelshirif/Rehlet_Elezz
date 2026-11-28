"""Keeps data fresh while the platform is running: hourly sync, continuous matching."""
import logging
import os
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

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
# What an hour's cycle owes and couldn't start because the last cycle's run of it was still
# going: it starts as soon as that run ends, not an hour later.
QUEUE = "queue"
_waiting = set()


# The queue's tasks whose turn hasn't come in the run under way. Replaced whole, never changed
# in place: the sync page reads it from another thread.
_queued = ()
# What the sync page is told about the scheduler itself (see scheduler_status). Kept in this
# process: it is the process that serves the page, and a restart starts it afresh.
ALIVE_WITHIN = timedelta(minutes=5)
_scheduler = {
    "thread": None, "in_pass": False, "beat_at": None, "next_cycle_at": None, "match_at": None, "match_ok": None,
}


def _short_tasks():
    """The queue's tasks, in the order it runs them."""
    from .sync_runner import ALL_COMMANDS

    return sorted((task for task in ALL_COMMANDS if task not in LONG_TASKS), key=lambda task: task != FIRST_IN_QUEUE)


def _run_queue(tasks):
    """The short tasks, one after another. SQLite takes one writer at a time: a dozen syncs
    starting together spent the cycle waiting on each other and lost items to "database is
    locked". Each is claimed only when its turn comes, so the panel shows it waiting, not running."""
    from .sync_runner import claim_task, run_claimed_task

    global _queued
    tasks = list(tasks)
    try:
        for place, task in enumerate(tasks):
            _queued = tuple(tasks[place + 1:])
            try:
                if claim_task(task):
                    run_claimed_task(task)
            except Exception:
                # One task that can't even be claimed must not take the rest of the queue with it.
                logger.exception("Sync queue could not run %s", task)
                close_old_connections()
    finally:
        _queued = ()


def start_sync_cycle():
    """A new hour: every task is owed a run. Each starts now if it can, or as soon as the run
    it still has going ends (see start_waiting_tasks)."""
    _waiting.update(LONG_TASKS)
    _waiting.add(QUEUE)
    start_waiting_tasks()


def start_waiting_tasks():
    """Start what the cycle owes and isn't running: the long tasks each in their own thread,
    the short ones in one queue."""
    from .sync_runner import ALL_COMMANDS, claim_task, run_claimed_task

    global _queue_thread
    for task in LONG_TASKS:
        if task not in _waiting:
            continue
        if task not in ALL_COMMANDS:
            _waiting.discard(task)
        elif claim_task(task):
            _waiting.discard(task)
            threading.Thread(target=run_claimed_task, args=(task,), daemon=True).start()
    if QUEUE not in _waiting or (_queue_thread and _queue_thread.is_alive()):
        return  # The last cycle's queue is still going; its tasks keep their turn.
    _waiting.discard(QUEUE)
    _queue_thread = threading.Thread(target=_run_queue, args=(_short_tasks(),), name="sync-queue", daemon=True)
    _queue_thread.start()


def waiting_tasks():
    """The tasks the current cycle owes and hasn't started: a long task whose last run is still
    going, the queue's tasks its run hasn't reached, and every task of the queue while the
    cycle's own queue waits for the last cycle's to end."""
    # Copied in one step: the scheduler's thread changes the set while a page asks.
    owed = set(_waiting)
    waiting = (owed - {QUEUE}) | set(_queued)
    if QUEUE in owed:
        waiting.update(_short_tasks())
    return waiting


def run_matching_pass():
    """One matching pass, with how it ended kept for the sync page: a pass that fails every
    minute was invisible outside the log."""
    from .matcher import run_pending_matches

    try:
        run_pending_matches()
    except Exception:
        _scheduler.update(match_at=timezone.now(), match_ok=False)
        raise
    _scheduler.update(match_at=timezone.now(), match_ok=True)


def scheduler_status():
    """What the sync page shows about the scheduler: whether this process's own scheduler is
    going (its thread is up and began a pass in the last few minutes, or is in one now: a
    matching pass after a rescore takes longer than that), when the next hourly cycle is due,
    and when the last matching pass ended and how."""
    thread, beat = _scheduler["thread"], _scheduler["beat_at"]
    going = bool(thread and thread.is_alive() and beat)
    return {
        "alive": going and (_scheduler["in_pass"] or timezone.now() - beat <= ALIVE_WITHIN),
        "next_cycle_at": _scheduler["next_cycle_at"],
        "last_match_pass_at": _scheduler["match_at"],
        "last_match_pass_ok": _scheduler["match_ok"],
    }


def run_forever():
    from .alerts import send_match_digest
    from .sync_runner import reset_interrupted_tasks

    next_sync = 0.0
    next_digest = 0.0
    interrupted_reset = False
    _scheduler["thread"] = threading.current_thread()
    # This thread starts inside AppConfig.ready(): let Django finish loading first.
    time.sleep(STARTUP_DELAY_SECONDS)
    while True:
        close_old_connections()
        _scheduler.update(in_pass=True, beat_at=timezone.now())
        try:
            if not interrupted_reset:
                reset_interrupted_tasks()
                interrupted_reset = True
            if time.monotonic() >= next_sync:
                start_sync_cycle()
                # Only after it worked, so a locked database retries next pass, not next hour.
                next_sync = time.monotonic() + SYNC_INTERVAL_SECONDS
                _scheduler["next_cycle_at"] = timezone.now() + timedelta(seconds=SYNC_INTERVAL_SECONDS)
            elif _waiting:
                start_waiting_tasks()
            run_matching_pass()
            if time.monotonic() >= next_digest:
                send_match_digest()
                next_digest = time.monotonic() + DIGEST_INTERVAL_SECONDS
        except Exception:
            # A locked database or a network hiccup must not end the scheduler.
            logger.exception("Background sync pass failed")
        _scheduler["in_pass"] = False
        time.sleep(MATCH_INTERVAL_SECONDS)


def start_if_needed():
    if _should_start() and acquire_lock():
        threading.Thread(target=run_forever, name="background-sync", daemon=True).start()
