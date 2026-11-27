"""Short sync tasks run one after another; only the long ones run beside them."""
from unittest import mock

from django.test import SimpleTestCase

from listings import background
from listings.sync_runner import ALL_COMMANDS


class SyncQueueTests(SimpleTestCase):
    def setUp(self):
        background._queue_thread = None
        self.addCleanup(setattr, background, "_queue_thread", None)

    def test_the_queue_runs_each_task_in_turn_and_skips_one_already_running(self):
        ran = []
        with mock.patch("listings.sync_runner.claim_task", side_effect=lambda task: task != "aqar"), \
                mock.patch("listings.sync_runner.run_claimed_task", side_effect=ran.append):
            background._run_queue(["ads", "aqar", "requests"])
        self.assertEqual(ran, ["ads", "requests"])

    def test_a_cycle_starts_the_long_tasks_and_one_queue_for_the_rest(self):
        started = []

        class FakeThread:
            def __init__(self, target, args=(), name=None, daemon=None):
                started.append((target.__name__, args, name))

            def start(self):
                pass

            def is_alive(self):
                return True

        with mock.patch("listings.sync_runner.claim_task", return_value=True), \
                mock.patch.object(background.threading, "Thread", FakeThread):
            background.start_sync_cycle()
            first = list(started)
            # The next cycle finds the queue still working and leaves it to finish.
            background.start_sync_cycle()

        own_thread = [args[0] for name, args, _ in first if name == "run_claimed_task"]
        self.assertEqual(own_thread, list(background.LONG_TASKS))
        (queue,) = [args[0] for name, args, _ in first if name == "_run_queue"]
        self.assertEqual(queue[0], "backup_data")
        self.assertEqual(sorted([*queue, *own_thread]), sorted(ALL_COMMANDS))
        self.assertEqual(len([entry for entry in started if entry[0] == "_run_queue"]), 1)
