# listings/signals.py
from django.db.models import F, Q
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .matcher import (
    MATCH_FIELDS, find_matches_for_property, find_matches_for_request, recount_advert_photos, refresh_latest_match,
    refresh_requests_matched_to,
)
from .models import Property, PropertyImage, PropertyMatch, PropertyRequest, PropertyVideo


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


def _refresh_requests_matched_to(property_id):
    """Matches to a listing with neither photos to show nor a video are hidden, so its first
    such photo or video, or the loss of its last one, changes what its requests show."""
    refresh_requests_matched_to([property_id])


# A listing with no photo to show: it has none, or all it has are hidden (PropertyImage.NOT_SHOWN).
NONE_TO_SHOW = Q(image_count=F("advert_image_count"))


@receiver(post_save, sender=PropertyImage)
def count_added_image(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    listing = Property.objects.filter(pk=instance.property_id)
    if listing.filter(NONE_TO_SHOW).update(image_count=F("image_count") + 1):
        _refresh_requests_matched_to(instance.property_id)
    else:
        listing.update(image_count=F("image_count") + 1)
    if instance.clean_status in PropertyImage.NOT_SHOWN:
        recount_advert_photos([instance.property_id])


@receiver(post_delete, sender=PropertyImage)
def count_removed_image(sender, instance, **kwargs):
    listing = Property.objects.filter(pk=instance.property_id)
    listing.filter(image_count__gt=0).update(image_count=F("image_count") - 1)
    if instance.clean_status in PropertyImage.NOT_SHOWN:
        recount_advert_photos([instance.property_id])
    elif listing.filter(NONE_TO_SHOW).exists():
        _refresh_requests_matched_to(instance.property_id)
    if instance.image:
        instance.image.delete(save=False)
    if instance.cleaned_image:
        instance.cleaned_image.delete(save=False)


def _video_alone_decides(property_id):
    """Whether the listing has no photos, so a video is what shows or hides its matches."""
    return Property.objects.filter(pk=property_id, image_count=0).exists()


@receiver(post_save, sender=PropertyVideo)
def show_matches_of_filmed_listing(sender, instance, created, raw=False, **kwargs):
    if created and not raw and _video_alone_decides(instance.property_id):
        _refresh_requests_matched_to(instance.property_id)


@receiver(post_delete, sender=PropertyVideo)
def delete_video_file(sender, instance, **kwargs):
    if instance.video:
        instance.video.delete(save=False)
    if _video_alone_decides(instance.property_id):
        _refresh_requests_matched_to(instance.property_id)


@receiver(post_delete, sender=PropertyMatch)
def refresh_after_match_removed(sender, instance, **kwargs):
    refresh_latest_match([instance.request_id])
