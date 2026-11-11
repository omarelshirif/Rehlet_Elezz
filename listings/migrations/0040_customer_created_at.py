from django.db import migrations, models
from django.db.models import Min, OuterRef, Subquery


def date_existing_customers(apps, schema_editor):
    """A customer arrived with their first request, listing or inquiry, so that's their date.
    Adding the column stamps every old row with today, which would make them all look new."""
    Customer = apps.get_model("listings", "Customer")

    def earliest(model_name, field):
        rows = apps.get_model("listings", model_name).objects.filter(**{field: OuterRef("pk")})
        return Subquery(rows.order_by().values(field).annotate(first=Min("created_at")).values("first")[:1])

    dates = Customer.objects.annotate(
        first_request=earliest("PropertyRequest", "customer"),
        first_listing=earliest("Property", "owner"),
        first_inquiry=earliest("Inquiry", "customer"),
    ).values_list("pk", "first_request", "first_listing", "first_inquiry")

    by_date = {}
    for pk, *found in dates.iterator(chunk_size=5000):
        known = [value for value in found if value is not None]
        by_date.setdefault(min(known) if known else None, []).append(pk)
    for created_at, pks in by_date.items():
        for start in range(0, len(pks), 500):
            Customer.objects.filter(pk__in=pks[start:start + 500]).update(created_at=created_at)


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0039_listing_and_request_dates'),
    ]

    operations = [
        migrations.AddField(
            model_name='customer',
            name='created_at',
            field=models.DateTimeField(auto_now_add=True, db_index=True, null=True),
        ),
        migrations.RunPython(date_existing_customers, migrations.RunPython.noop),
    ]
