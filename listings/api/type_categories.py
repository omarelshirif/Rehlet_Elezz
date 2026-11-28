"""Listings carry some seventy types as their sources wrote them ("أرض", "أرض سكنية", "عمارة
تجارية"). A menu offers the ten broad kinds of the request form instead, each standing for
its types, by the same rule the matcher pairs a request's kind with a listing's type."""
from collections import Counter

from listings.matcher import canonical_property_type, norm_text, type_category
from listings.models import PropertyRequest

# The ten kinds as the request form writes them, by the matcher's own key for each.
CATEGORY_LABELS = {norm_text(label): label for label, _ in PropertyRequest.PROPERTY_TYPE_CHOICES}
# Types that are none of them ("عقار", "بيت ريفي"): still listed, so every listing can be reached.
OTHER_CATEGORY = 'أخرى'


def category_of(property_type):
    return CATEGORY_LABELS.get(type_category(canonical_property_type(property_type)), OTHER_CATEGORY)


def by_category(type_counts):
    """[(kind, Counter of its types)] in the request form's order, without the empty kinds."""
    groups = {}
    for name, count in type_counts.items():
        groups.setdefault(category_of(name), Counter())[name] = count
    return [(label, groups[label]) for label in (*CATEGORY_LABELS.values(), OTHER_CATEGORY) if label in groups]
