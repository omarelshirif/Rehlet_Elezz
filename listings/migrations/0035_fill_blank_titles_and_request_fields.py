from django.db import migrations

SALE = {"للبيع", "بيع", "شراء", "للشراء"}
RENT = {"للإيجار", "إيجار"}


def _budget(low, high):
    low_text, high_text = (f"{int(value):,}" if value else None for value in (low, high))
    if low_text and high_text:
        return f"{low_text} ريال" if low == high else f"{low_text} - {high_text} ريال"
    if high_text:
        return f"حتى {high_text} ريال"
    return f"من {low_text} ريال" if low_text else None


def fill(apps, schema_editor):
    Property = apps.get_model("listings", "Property")
    PropertyRequest = apps.get_model("listings", "PropertyRequest")

    untitled = []
    for prop in Property.objects.filter(title__regex=r"^\s*$"):
        place = prop.district or prop.city
        title = " ".join(filter(None, (prop.property_type, prop.purpose))) + (f" في {place}" if place else "")
        prop.title = title.strip() or "عقار"
        untitled.append(prop)
    Property.objects.bulk_update(untitled, ["title"], batch_size=200)

    changed = []
    for request in PropertyRequest.objects.all():
        request_type = request.request_type or ("شراء" if request.purpose in SALE else "إيجار" if request.purpose in RENT else "")
        price_display = _budget(request.min_price, request.max_price) or request.price_display
        if request_type != request.request_type or price_display != request.price_display:
            request.request_type = request_type
            request.price_display = price_display
            changed.append(request)
    PropertyRequest.objects.bulk_update(changed, ["request_type", "price_display"], batch_size=200)


class Migration(migrations.Migration):
    dependencies = [("listings", "0034_staff_edits_and_match_sort")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
