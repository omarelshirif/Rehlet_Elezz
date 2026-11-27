from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0053_sync_state_without_progress'),
    ]

    operations = [
        migrations.CreateModel(
            name='SourceKey',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('source', models.CharField(max_length=20, unique=True)),
                ('value', models.TextField(blank=True, default='')),
                ('saved_at', models.DateTimeField(blank=True, null=True)),
                ('refused_at', models.DateTimeField(blank=True, null=True)),
            ],
        ),
    ]