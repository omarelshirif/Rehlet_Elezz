from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0064_property_owner_accepted'),
    ]

    operations = [
        migrations.AddField(
            model_name='propertyrequest',
            name='phone_asked_at',
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
