"""Scores every stored match again, after the way a match is scored has changed."""
from collections import defaultdict

from django.core.management.base import BaseCommand
from django.utils import timezone

from listings.matcher import PROPERTY_ROW_FIELDS, REQUEST_ROW_FIELDS, _chunks, refresh_latest_match, score_match
from listings.models import Property, PropertyMatch, PropertyRequest


class Command(BaseCommand):
    help = "Scores every stored match again. Only the score changes: handled and sent marks stay."

    def handle(self, *args, **options):
        now = timezone.now()
        requests = {row["id"]: row for row in PropertyRequest.objects.values(*REQUEST_ROW_FIELDS)}
        properties = {row["id"]: row for row in Property.objects.values(*PROPERTY_ROW_FIELDS)}
        changed = defaultdict(list)
        total = 0
        rows = PropertyMatch.objects.values_list("id", "request_id", "property_id", "match_score")
        for match_id, request_id, property_id, old in rows.iterator(chunk_size=5000):
            total += 1
            new = score_match(requests[request_id], properties[property_id], now)
            if new != old:
                changed[new].append(match_id)
        for score, ids in changed.items():
            for chunk in _chunks(ids):
                PropertyMatch.objects.filter(id__in=chunk).update(match_score=score)
        # Every listing now carries today's newness, so none is queued again for having aged.
        Property.objects.filter(matched_at__isnull=False).update(matched_at=now)
        refresh_latest_match(set(requests))
        rescored = sum(len(ids) for ids in changed.values())
        self.stdout.write(f"matches: {total} | rescored: {rescored}")
