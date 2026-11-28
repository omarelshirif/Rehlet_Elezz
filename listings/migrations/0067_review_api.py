import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Additive, so it can be applied while the code from before it is still running: one
    nullable column and two indexes. The rest changes nothing in the database."""

    dependencies = [
        ('listings', '0066_property_duplicate_of'),
    ]

    operations = [
        migrations.AddField(
            model_name='customer',
            name='same_as',
            field=models.ForeignKey(
                blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='other_accounts', to='listings.customer',
            ),
        ),
        migrations.AddIndex(
            model_name='property',
            index=models.Index(fields=['listing_kind', 'created_at'], name='property_kind_created'),
        ),
        migrations.AddIndex(
            model_name='propertymatch',
            index=models.Index(
                condition=models.Q(('is_sent_to_customer', True)), fields=['request'], name='match_sent_to_customer',
            ),
        ),
        # A field's default and what deleting a customer does to their rows live in Django, not
        # in the tables: recorded here without touching them (on SQLite, AlterField would
        # rebuild the whole requests table for a default).
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name='propertyrequest',
                    name='region',
                    field=models.CharField(default='', max_length=100, verbose_name='المنطقة'),
                ),
                migrations.AlterField(
                    model_name='propertyrequest',
                    name='customer',
                    field=models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name='requests', to='listings.customer',
                    ),
                ),
                migrations.AlterField(
                    model_name='inquiry',
                    name='customer',
                    field=models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name='inquiries', to='listings.customer',
                    ),
                ),
            ],
        ),
    ]
