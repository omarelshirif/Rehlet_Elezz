from django.db import migrations, models

OWNERS_LIST = "https://dealapp.sa/ar/tabs/marketplace/owners-properties"


def mark_accepted(apps, schema_editor):
    """Our listings that came from DealApp's owners' list got there by their owner's acceptance."""
    Property = apps.get_model("listings", "Property")
    Property.objects.filter(is_agency_property=True, listing_kind="ad", link=OWNERS_LIST).update(owner_accepted=True)


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0063_property_advert_image_count'),
    ]

    operations = [
        migrations.AddField(
            model_name='property',
            name='owner_accepted',
            field=models.BooleanField(db_default=False, default=False, editable=False),
        ),
        migrations.RunPython(mark_accepted, migrations.RunPython.noop),
    ]
