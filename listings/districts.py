"""What may go in a listing's district field. A source that gives the district only inside an
address or a description can hand over a street, a whole address or a piece of the advert's
text; those end up in the district filter visitors see and match no request."""
import re

from django.core.cache import cache

# Nothing a district's name has: digits, line breaks, punctuation, symbols and emoji.
NOT_IN_A_NAME = re.compile(r"[^\w\s\-]|[\d_\n]")
MAX_LENGTH = 45
MAX_WORDS = 7
STREET_STARTS = ("شارع", "طريق")
SPELLINGS_CACHE_SECONDS = 600


def clean_district(value):
    """The district in what a source gave as one, or "" when there isn't one to read.
    "شارع أحمد الغزالي حي العارض" is العارض, "شارع حمادة ضاحية نمار" is ضاحية نمار, and a piece
    of an advert's text is nothing."""
    if "\n" in str(value or ""):
        return ""
    text = " ".join(str(value or "").split())
    # The source's own number for the advert, left on the end of an address.
    text = re.sub(r"(?:\s+\d+)+$", "", text)
    if " حي " in f" {text}":
        text = f" {text}".rsplit(" حي ", 1)[1].strip()
    elif text.split(" ", 1)[0] in STREET_STARTS:
        # A street is not a district; "ضاحية" names one the way "حي" does.
        text = text[text.index(" ضاحية ") + 1:] if " ضاحية " in text else ""
    if not text or len(text) > MAX_LENGTH or len(text.split()) > MAX_WORDS or NOT_IN_A_NAME.search(text):
        return ""
    return text


def district_spellings():
    """{district key: every spelling listings carry for it}: "أحد" and "احد" are one district
    to the matcher, so a filter set to one of them finds the listings written the other way."""
    from .matcher import district_key
    from .models import Property

    def build():
        spellings = {}
        names = Property.objects.exclude(district__isnull=True).exclude(district="").order_by()
        for name in names.values_list("district", flat=True).distinct():
            key = district_key(name)
            # What is no district's name has no key, and must not pass for another spelling
            # of everything else that has none.
            if key:
                spellings.setdefault(key, []).append(name)
        return spellings

    return cache.get_or_set("district-spellings", build, SPELLINGS_CACHE_SECONDS)


def every_spelling_of(names):
    """The chosen districts with the other ways listings spell them."""
    from .matcher import district_key

    spellings = district_spellings()
    found = set(names)
    for name in names:
        found.update(spellings.get(district_key(name), ()))
    return found
