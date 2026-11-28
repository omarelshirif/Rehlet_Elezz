from collections import defaultdict

from django.db import migrations, models
from django.db.models import Count


def count_existing_matches(apps, schema_editor):
    from listings.matcher import visible_match_q

    PropertyMatch = apps.get_model("listings", "PropertyMatch")
    PropertyRequest = apps.get_model("listings", "PropertyRequest")
    if not PropertyMatch.objects.exists():
        # A new database: nothing to count, and the rule reads tables later migrations add.
        return
    by_count = defaultdict(list)
    for row in PropertyMatch.objects.filter(visible_match_q()).order_by().values("request_id").annotate(n=Count("id")):
        by_count[row["n"]].append(row["request_id"])
    for count, ids in by_count.items():
        for start in range(0, len(ids), 500):
            PropertyRequest.objects.filter(pk__in=ids[start:start + 500]).update(visible_matches=count)


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0040_customer_created_at'),
    ]

    operations = [
        migrations.AddField(
            model_name='propertyrequest',
            name='visible_matches',
            field=models.IntegerField(default=0, editable=False),
        ),
        migrations.RunPython(count_existing_matches, migrations.RunPython.noop),
    ]
