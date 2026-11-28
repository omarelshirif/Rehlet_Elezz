from django.db import migrations, models
from django.db.models import Count


def count_adverts(apps, schema_editor):
    """Photos already found to be adverts: record how many each listing has."""
    Property = apps.get_model("listings", "Property")
    PropertyImage = apps.get_model("listings", "PropertyImage")
    adverts = PropertyImage.objects.filter(clean_status="ad").order_by().values_list("property_id").annotate(n=Count("id"))
    for property_id, count in adverts:
        Property.objects.filter(pk=property_id).update(advert_image_count=count)


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0062_image_cleaning'),
    ]

    operations = [
        migrations.AddField(
            model_name='property',
            name='advert_image_count',
            field=models.PositiveIntegerField(db_default=0, default=0, editable=False),
        ),
        migrations.RunPython(count_adverts, migrations.RunPython.noop),
    ]
