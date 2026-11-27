"""A customer is their phone number: the same number is the same customer whatever name it
comes with. Other names are kept beside the customer, and a customer whose number turns out
to be another customer's is folded into that one."""
from django.db import transaction
from django.utils import timezone

from listings.models import Customer, CustomerName, Inquiry, Property, PropertyRequest

# What gets saved when the source gave no name; any real name replaces these.
PLACEHOLDER_NAMES = {"", "عميل", "عميل غير معروف", "عميل واتساب"}


def note_name(customer, name, source):
    """Records that the customer came with this name, when it isn't the one on file."""
    name = str(name or "").strip()[:200]
    if name in PLACEHOLDER_NAMES or name == customer.name:
        return
    if (customer.name or "").strip() in PLACEHOLDER_NAMES:
        customer.name = name
        customer.save(update_fields=["name"])
        customer.names.filter(name=name).delete()
        return
    now = timezone.now()
    row, created = CustomerName.objects.get_or_create(
        customer=customer, name=name, defaults={"source": source, "first_seen_at": now, "last_seen_at": now},
    )
    if not created:
        row.last_seen_at = now
        row.save(update_fields=["last_seen_at"])


def customer_for_phone(phone, name, source, **defaults):
    """The customer with this number, created if new; a different name is noted, not lost."""
    customer, created = Customer.objects.get_or_create(phone=phone, defaults={"name": name, **defaults})
    if not created:
        note_name(customer, name, source)
    return customer


@transaction.atomic
def merge_customers(keep, other):
    """Folds `other` into `keep`: everything it had moves over and its name is kept as another name."""
    PropertyRequest.objects.filter(customer=other).update(customer=keep)
    Inquiry.objects.filter(customer=other).update(customer=keep)
    Property.objects.filter(owner=other).update(owner=keep)
    Property.objects.filter(final_customer=other).update(final_customer=keep)
    carried = [(row.name, row.source, row.first_seen_at, row.last_seen_at) for row in other.names.all()]
    other_name, other_created = other.name, other.created_at
    filled = {
        field: getattr(other, field)
        for field in ("external_id", "email", "identity", "phone_pulled_at")
        if not getattr(keep, field) and getattr(other, field)
    }
    other.delete()  # first, so its external id is free to move

    for field, value in filled.items():
        setattr(keep, field, value)
    if filled:
        keep.save(update_fields=list(filled))
    for name, source, first_seen, last_seen in carried:
        if name != keep.name:
            CustomerName.objects.get_or_create(
                customer=keep, name=name,
                defaults={"source": source, "first_seen_at": first_seen, "last_seen_at": last_seen},
            )
    if other_name not in PLACEHOLDER_NAMES and other_name != keep.name:
        if keep.name in PLACEHOLDER_NAMES:
            keep.name = other_name
            keep.save(update_fields=["name"])
            keep.names.filter(name=other_name).delete()
        else:
            CustomerName.objects.get_or_create(
                customer=keep, name=other_name,
                defaults={"source": "merge", "first_seen_at": other_created or timezone.now()},
            )
    return keep


def claim_phone(customer, phone, pulled=False):
    """Gives the customer this number and returns whoever holds it afterwards.

    When another customer already has the number they are the same person, so `customer` is
    folded into that one. None when both come from the source under different ids: the next
    sync would bring the folded one back, so they're left apart.
    """
    holder = Customer.objects.filter(phone=phone).exclude(pk=customer.pk).first()
    if holder is None:
        customer.phone = phone
        fields = ["phone"]
        if pulled:
            customer.phone_pulled_at = timezone.now()
            fields.append("phone_pulled_at")
        customer.save(update_fields=fields)
        return customer
    if holder.external_id and customer.external_id and holder.external_id != customer.external_id:
        return None
    if pulled:
        holder.phone_pulled_at = timezone.now()
        holder.save(update_fields=["phone_pulled_at"])
    return merge_customers(holder, customer)
