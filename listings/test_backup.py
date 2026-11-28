import shutil
import sqlite3
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APITestCase

from listings import sync_runner
from listings.management.commands import backup_data
from listings.models import SyncState


def make_database(path):
    connection = sqlite3.connect(path)
    with connection:
        connection.execute("create table listings (id integer)")
        connection.execute("insert into listings values (1), (2)")
    connection.close()


class BackupCommandTests(TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.source = self.root / "live.sqlite3"
        make_database(self.source)
        self.folder = self.root / "backups"
        self.media = self.root / "media"
        (self.media / "properties").mkdir(parents=True)
        (self.media / "properties" / "a.jpg").write_bytes(b"image")

        databases = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": self.source}}
        # Only the command reads this: the test's own connection keeps its settings.
        patcher = mock.patch.object(backup_data.settings, "DATABASES", databases)
        patcher.start()
        self.addCleanup(patcher.stop)
        override = override_settings(BACKUP_DIR=str(self.folder), BACKUP_INCLUDES_IMAGES=False, MEDIA_ROOT=str(self.media))
        override.enable()
        self.addCleanup(override.disable)

    def _run(self, **options):
        out = StringIO()
        call_command("backup_data", stdout=out, **options)
        return out.getvalue()

    def _copies(self):
        return sorted(path.name for path in self.folder.glob("db-*.sqlite3"))

    def test_copy_has_the_data_and_nothing_partial_is_left(self):
        self._run()
        copies = list(self.folder.glob("db-*.sqlite3"))
        self.assertEqual(len(copies), 1)
        connection = sqlite3.connect(copies[0])
        self.assertEqual(connection.execute("select count(*) from listings").fetchone()[0], 2)
        connection.close()
        self.assertEqual(list(self.folder.glob("*.partial")), [])

    def test_runs_once_a_day(self):
        self._run()
        before = list(self.folder.glob("db-*.sqlite3"))[0].stat().st_mtime_ns
        self.assertIn("موجودة", self._run())
        self.assertEqual(list(self.folder.glob("db-*.sqlite3"))[0].stat().st_mtime_ns, before)

    def test_keeps_the_newest_seven_and_only_touches_its_own_files(self):
        self.folder.mkdir()
        for day in range(1, 10):
            (self.folder / f"db-2026-01-0{day}.sqlite3").write_bytes(b"old")
        (self.folder / "my-notes.txt").write_text("keep me")
        (self.folder / "db_before_something.sqlite3").write_bytes(b"manual")
        with mock.patch("listings.management.commands.backup_data.timezone.localdate", return_value=date(2026, 2, 1)):
            self._run()
        copies = self._copies()
        self.assertEqual(len(copies), 7)
        self.assertEqual(copies[-1], "db-2026-02-01.sqlite3")
        self.assertNotIn("db-2026-01-03.sqlite3", copies)
        self.assertTrue((self.folder / "my-notes.txt").exists())
        self.assertTrue((self.folder / "db_before_something.sqlite3").exists())

    def test_images_are_copied_only_when_asked_and_only_once(self):
        self._run()
        self.assertFalse((self.folder / "media").exists())
        with override_settings(BACKUP_INCLUDES_IMAGES=True):
            self.assertIn("صور جديدة عددها 1", self._run(force=True))
            self.assertTrue((self.folder / "media" / "properties" / "a.jpg").exists())
            self.assertIn("صور جديدة عددها 0", self._run(force=True))

    def test_failed_check_leaves_no_copy_and_raises(self):
        with mock.patch.object(backup_data.Command, "_integrity_check", return_value="malformed"):
            with self.assertRaises(CommandError):
                self._run()
        self.assertEqual(self._copies(), [])
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_is_part_of_the_hourly_cycle(self):
        self.assertIn("backup_data", sync_runner.ALL_COMMANDS)
        self.assertNotIn("backup_data", sync_runner.TASK_COMMANDS)


class BackupStatusTests(APITestCase):
    def test_panel_status_reports_the_backup(self):
        self.client.force_authenticate(User.objects.create_user(username="s40", password="pw12345678", is_staff=True))
        self.assertIsNone(self.client.get("/api/employee/sync/status/").data["backup"]["last_success_at"])
        SyncState.objects.create(task="backup_data", status=SyncState.FAILED, last_message="فشل")
        backup = self.client.get("/api/employee/sync/status/").data["backup"]
        self.assertEqual(backup["status"], SyncState.FAILED)
        self.assertEqual(backup["last_message"], "فشل")
        self.assertEqual([task["task"] for task in self.client.get("/api/employee/sync/status/").data["tasks"]], ["ads", "requests", "aqar", "marketing", "haraj", "wasalt", "propertyfinder"])
