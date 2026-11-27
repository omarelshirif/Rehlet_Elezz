import json
from pathlib import Path

import django.db.models.deletion
from django.db import migrations, models

CATALOG = Path(__file__).resolve().parent.parent / "sync_cities.json"
# The syncs pulled Riyadh only until now, so it stays chosen and keeps its progress.
FIRST_CITY = "الرياض"
CITY_TASKS = ("ads", "requests", "aqar", "marketing")


def load_cities(apps, schema_editor):
    SyncCity = apps.get_model("listings", "SyncCity")
    SyncProgress = apps.get_model("listings", "SyncProgress")
    SyncState = apps.get_model("listings", "SyncState")

    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    SyncCity.objects.bulk_create(
        SyncCity(
            name=row["name"], dealapp_id=row["dealapp_id"], aqar_id=row["aqar_id"],
            is_selected=row["name"] == FIRST_CITY,
        )
        for row in rows
    )
    first = SyncCity.objects.get(name=FIRST_CITY)
    SyncProgress.objects.bulk_create(
        SyncProgress(
            task=state.task, city=first, checkpoint=state.checkpoint,
            full_scan_cursor=state.full_scan_cursor, last_full_scan_at=state.last_full_scan_at,
        )
        for state in SyncState.objects.filter(task__in=CITY_TASKS)
    )


def restore_progress(apps, schema_editor):
    SyncProgress = apps.get_model("listings", "SyncProgress")
    SyncState = apps.get_model("listings", "SyncState")
    for progress in SyncProgress.objects.filter(city__name=FIRST_CITY):
        SyncState.objects.filter(task=progress.task).update(
            checkpoint=progress.checkpoint, full_scan_cursor=progress.full_scan_cursor,
            last_full_scan_at=progress.last_full_scan_at,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0051_request_wishes'),
    ]

    operations = [
        migrations.CreateModel(
            name='SyncCity',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, unique=True)),
                ('dealapp_id', models.CharField(blank=True, max_length=24)),
                ('aqar_id', models.PositiveIntegerField(blank=True, null=True)),
                ('is_selected', models.BooleanField(default=False)),
            ],
        ),
        migrations.CreateModel(
            name='SyncProgress',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('task', models.CharField(max_length=20)),
                ('checkpoint', models.DateTimeField(blank=True, help_text='Everything new up to here is synced', null=True)),
                ('full_scan_cursor', models.DateTimeField(blank=True, help_text='How far back the running 30-day scan got', null=True)),
                ('last_full_scan_at', models.DateTimeField(blank=True, null=True)),
                ('city', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='progress', to='listings.synccity')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('task', 'city'), name='one_progress_per_task_and_city')],
            },
        ),
        migrations.RunPython(load_cities, restore_progress),
    ]
