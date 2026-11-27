from django.db import migrations


def recount_matches(apps, schema_editor):
    """Matches to listings without photos are now hidden: recount what each request shows."""
    from listings.matcher import refresh_latest_match

    PropertyRequest = apps.get_model("listings", "PropertyRequest")
    refresh_latest_match(list(PropertyRequest.objects.values_list("id", flat=True)))


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0041_request_match_count'),
    ]

    operations = [
        migrations.RunPython(recount_matches, migrations.RunPython.noop),
    ]
