"""Says how large the database is and what of it could be given back to the disk, and gives
it back only when told to.

With no option it only reports: the file and its write-ahead log, the space already free inside
the file, the stored matches nobody will ever see, the sign-in tokens that ran out, and the
snapshots of the database taken by hand that are lying about. It deletes nothing, ever.

--checkpoint folds the write-ahead log back into the file and empties it.
--vacuum rewrites the file without its free space. It needs about the file's own size free on
the disk and holds the database while it works, so every sync and every save waits for it:
run it by hand at a quiet hour. It belongs to no schedule.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from listings.matcher import MIN_VISIBLE_SCORE
from listings.models import PropertyMatch

MEGABYTE = 1024 * 1024
# Where snapshots taken by hand have been left: beside manage.py and in the backups folder.
SNAPSHOT_PATTERNS = ("db-*.sqlite3", "db_before_*")


def megabytes(size) -> str:
    return f"{size / MEGABYTE:,.1f} ميجا"


def file_size(path) -> int:
    try:
        return Path(path).stat().st_size
    except (OSError, ValueError):
        return 0


def manual_snapshots(folders):
    """The by-hand snapshots in these folders as (path, size, days old), oldest first."""
    now = timezone.now().timestamp()
    found = []
    for folder in folders:
        for pattern in SNAPSHOT_PATTERNS:
            for path in Path(folder).glob(pattern):
                if path.is_file():
                    found.append((path, path.stat().st_size, int((now - path.stat().st_mtime) // 86400)))
    return sorted(set(found), key=lambda entry: -entry[2])


class Command(BaseCommand):
    help = "يعرض حجم قاعدة البيانات وما يمكن استرجاعه من مساحتها، وينفّذ الصيانة فقط بخيار صريح"

    def add_arguments(self, parser):
        parser.add_argument("--checkpoint", action="store_true", help="أدخل سجل الكتابة (WAL) في الملف وأفرغه")
        parser.add_argument("--vacuum", action="store_true", help="أعد كتابة الملف بلا مساحته الفارغة (يوقف الكتابة أثناء العمل)")

    def _pragma(self, name):
        with connection.cursor() as cursor:
            cursor.execute(f"PRAGMA {name}")
            return cursor.fetchone()[0]

    def _run(self, statement):
        with connection.cursor() as cursor:
            cursor.execute(statement)

    def handle(self, *args, **options):
        if connection.vendor != "sqlite":
            raise CommandError("هذا الأمر لقاعدة SQLite المحلية فقط.")
        database = connection.settings_dict["NAME"]
        self._report(database)
        if options["checkpoint"]:
            self._run("PRAGMA wal_checkpoint(TRUNCATE)")
            self.stdout.write(f"✅ أُفرغ سجل الكتابة: {megabytes(file_size(f'{database}-wal'))}")
        if options["vacuum"]:
            before = file_size(database)
            self._run("VACUUM")
            self.stdout.write(f"✅ أُعيدت كتابة الملف: {megabytes(before)} ← {megabytes(file_size(database))}")
        if not (options["checkpoint"] or options["vacuum"]):
            self.stdout.write("لم يتغيّر شيء. للتنفيذ: --checkpoint أو --vacuum (في وقت هادئ).")

    def _report(self, database):
        page_size = self._pragma("page_size")
        free = self._pragma("freelist_count") * page_size
        self.stdout.write(
            f"الملف: {megabytes(file_size(database))} | سجل الكتابة (WAL): {megabytes(file_size(f'{database}-wal'))}"
            f" | فارغ داخل الملف ويُسترجع بـ --vacuum: {megabytes(free)}"
        )
        matches = PropertyMatch.objects
        untouched = Q(is_sent_to_customer=False, is_handled=False)
        hidden = matches.filter(untouched, match_score__lt=MIN_VISIBLE_SCORE).count()
        ended = matches.filter(untouched).filter(Q(property__is_active=False) | Q(request__is_active=False)).count()
        self.stdout.write(
            f"التوافقات المخزّنة: {matches.count():,} | تحت حد الظهور ({MIN_VISIBLE_SCORE}) ولم تُرسل: {hidden:,}"
            f" | لعقار أو طلب منتهٍ ولم تُرسل: {ended:,} (تقرير فقط: لا يحذفها هذا الأمر)"
        )
        self.stdout.write(f"رموز دخول منتهية: {self._expired_tokens():,} (تُحذف بالأمر flushexpiredtokens)")
        snapshots = manual_snapshots([settings.BASE_DIR, Path(settings.BASE_DIR).parent / "backups"])
        if snapshots:
            total = sum(size for _, size, _ in snapshots)
            self.stdout.write(f"لقطات يدوية للقاعدة: {len(snapshots)} ملفًا، {megabytes(total)} (تقرير فقط، لا يُحذف شيء):")
            for path, size, days in snapshots:
                self.stdout.write(f"   {path} | {megabytes(size)} | منذ {days} يومًا")

    @staticmethod
    def _expired_tokens():
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

        return OutstandingToken.objects.filter(expires_at__lte=timezone.now()).count()
