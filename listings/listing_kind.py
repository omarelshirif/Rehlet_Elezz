"""What a listing really is when its source filed it under the building it sits in.

On DealApp the advertiser picks the type from a list, and many pick the building's: a flat for
rent is saved as "عمارة" with the whole plot's area, under a title that says "شقة للإيجار".
A customer asking for a building then gets offered a flat. The title's own first word settles
it, but only this one way round: a unit filed as a whole building. Other disagreements between
a title and its type are too often the title being loose ("مكتب الصدارة..." on a plot of land).
"""
from .haraj import plain

# How a title starts when it offers a single unit, as the platform writes the kind.
UNITS = {
    "شقه": "شقة", "شقق": "شقة",
    "غرفه": "غرفة", "غرف": "غرفة",
    "استديو": "استوديو", "استوديو": "استوديو",
}
# How a type starts when it means a whole building.
WHOLE_BUILDINGS = {"عماره", "برج", "فيلا", "قصر", "دور", "استراحه", "شاليه", "فندق", "معرض"}


def kind_offered(title, property_type):
    """The listing's type, or the unit its title names when the type is the building's."""
    title_words, type_words = plain(title).split(), plain(property_type).split()
    if not title_words or not type_words:
        return property_type
    unit = UNITS.get(title_words[0].strip("،,.؛:()-/"))
    return unit if unit and type_words[0] in WHOLE_BUILDINGS else property_type
