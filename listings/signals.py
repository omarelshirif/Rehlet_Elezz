# listings/signals.py
from django.db.models import F
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .matcher import MATCH_FIELDS, find_matches_for_property, find_matches_for_request, refresh_latest_match
from .models import Property, PropertyImage, PropertyMatch, PropertyRequest


def _handle_save(model, instance, created, update_fields, match):
    if created:
        match(instance)
    elif update_fields is None or MATCH_FIELDS & set(update_fields):
        # An edit may change what this row matches: queue it for the background pass.
        model.objects.filter(pk=instance.pk).update(matched_at=None)


@receiver(post_save, sender=Property)
def auto_match_property(sender, instance, created, update_fields=None, raw=False, **kwargs):
    if not raw:
        _handle_save(Property, instance, created, update_fields, find_matches_for_property)


@receiver(post_save, sender=PropertyRequest)
def auto_match_request(sender, instance, created, update_fields=None, raw=False, **kwargs):
    if not raw:
        _handle_save(PropertyRequest, instance, created, update_fields, find_matches_for_request)


@receiver(post_save, sender=PropertyImage)
def count_added_image(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        Property.objects.filter(pk=instance.property_id).update(image_count=F("image_count") + 1)


@receiver(post_delete, sender=PropertyImage)
def count_removed_image(sender, instance, **kwargs):
    Property.objects.filter(pk=instance.property_id, image_count__gt=0).update(image_count=F("image_count") - 1)
    if instance.image:
        instance.image.delete(save=False)


@receiver(post_delete, sender=PropertyMatch)
def refresh_after_match_removed(sender, instance, **kwargs):
    refresh_latest_match([instance.request_id])
