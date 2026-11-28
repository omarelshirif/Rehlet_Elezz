import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0065_propertyrequest_phone_asked_at'),
    ]

    operations = [
        migrations.AddField(
            model_name='property',
            name='duplicate_of',
            field=models.ForeignKey(
                blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='duplicates', to='listings.property',
            ),
        ),
    ]
