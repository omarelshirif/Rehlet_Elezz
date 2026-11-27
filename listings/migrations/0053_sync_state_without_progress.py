from django.db import migrations


class Migration(migrations.Migration):
    """Progress now lives per city in SyncProgress; 0052 copied it there."""

    dependencies = [
        ('listings', '0052_sync_cities'),
    ]

    operations = [
        migrations.RemoveField(model_name='syncstate', name='checkpoint'),
        migrations.RemoveField(model_name='syncstate', name='full_scan_cursor'),
        migrations.RemoveField(model_name='syncstate', name='last_full_scan_at'),
    ]
