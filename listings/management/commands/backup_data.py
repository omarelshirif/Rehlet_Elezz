"""Daily backup: a safe copy of the database, plus the images when BACKUP_DIR is set.

Runs with every hourly cycle and does nothing once today's copy exists, so a PC that
was off at any particular time still gets its backup when it next runs.
"""
import re
import shutil
import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

KEEP_DAYS = 7
BACKUP_NAME = re.compile(r"db-\d{4}-\d{2}-\d{2}\.sqlite3")


def backup_folder():
    return Path(settings.BACKUP_DIR)


class Command(BaseCommand):
    help = "ينسخ قاعدة البيانات مرة في اليوم، ويحتفظ بآخر 7 نسخ"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="انسخ حتى لو نسخة اليوم موجودة")

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        if database["ENGINE"] != "django.db.backends.sqlite3":
            self.stdout.write("قاعدة البيانات ليست SQLite، تم تخطي النسخ.")
            return

        folder = backup_folder()
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"db-{timezone.localdate():%Y-%m-%d}.sqlite3"

        if target.exists() and not options["force"]:
            self.stdout.write(f"نسخة اليوم موجودة: {target.name}")
            return

        self._copy_database(database["NAME"], target)
        self._remove_old_copies(folder)
        images = self._copy_images(folder) if settings.BACKUP_INCLUDES_IMAGES else None

        size = target.stat().st_size // (1024 * 1024)
        note = f"، ومعها صور جديدة عددها {images}" if images is not None else ""
        self.stdout.write(self.style.SUCCESS(f"اكتمل النسخ الاحتياطي: {target.name} ({size} ميجابايت){note}"))

    def _copy_database(self, source_path, target):
        # A half-written file must never look like a good backup, so it gets its name last.
        partial = target.with_suffix(".partial")
        source = sqlite3.connect(source_path, timeout=60)
        copy = sqlite3.connect(partial)
        try:
            # SQLite's own backup, which stays consistent while the sync keeps writing.
            with copy:
                source.backup(copy)
            result = self._integrity_check(copy)
        finally:
            source.close()
            copy.close()
        if result != "ok":
            partial.unlink(missing_ok=True)
            raise CommandError(f"فشل فحص النسخة الاحتياطية: {result}")
        partial.replace(target)

    def _integrity_check(self, connection):
        return connection.execute("PRAGMA integrity_check").fetchone()[0]

    def _remove_old_copies(self, folder):
        # Dated names sort by date. Only this command's own files are ever touched.
        copies = sorted(path for path in folder.iterdir() if BACKUP_NAME.fullmatch(path.name))
        for old in copies[:-KEEP_DAYS]:
            old.unlink()

    def _copy_images(self, folder):
        source = Path(settings.MEDIA_ROOT)
        destination = folder / "media"
        copied = 0
        for path in source.rglob("*"):
            target = destination / path.relative_to(source)
            # Images never change once saved, so only new ones need copying.
            if path.is_file() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
                copied += 1
        return copied
