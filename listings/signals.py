# listings/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Property, PropertyRequest

@receiver(post_save, sender=Property)
def auto_match_property(sender, instance, created, **kwargs):
    if created:
        from .matcher import find_matches_for_property
        find_matches_for_property(instance)

@receiver(post_save, sender=PropertyRequest)
def auto_match_request(sender, instance, created, **kwargs):
    if created:
        from .matcher import find_matches_for_request
        find_matches_for_request(instance)