"""One format for phone numbers, so a customer isn't duplicated by how a number is typed."""
import re
from datetime import timedelta

from django.conf import settings
from django.db.models import F
from django.utils import timezone

SAUDI_COUNTRY_CODE = "966"
# The order requests are asked about in: by the day the customer posted, then by when we got them.
# The day's own requests come first, and what is left of a source's daily limit goes to older ones.
NEWEST_FIRST = (F("requested_at").desc(nulls_last=True), "-id")
UNDER_REVIEW = "error.user.underReview"


def pulled_today():
    """The customers DealApp was asked about in the last 24 hours. DealApp records every ask
    against the account's daily allowance whether or not a number came back, so these are the
    asks, and some of them have no number (see phone_pulls.record_ask)."""
    from listings.models import Customer  # the models import this module

    # Haraj's numbers are counted against Haraj's own limit (see haraj_phones).
    return Customer.objects.filter(phone_pulled_at__gte=timezone.now() - timedelta(hours=24)).exclude(
        external_id__startswith="haraj-"
    )


def pulls_left(pulled):
    """How many more numbers may be asked for automatically, given how many were in the last 24 hours.
    DealApp put the account under review after about a hundred asks in a row."""
    return max(0, settings.DEALAPP_PHONE_DAILY_LIMIT - pulled)


def is_under_review(response):
    """Whether DealApp refused because the account is under review, which only its support lifts."""
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return False
    return isinstance(error, dict) and error.get("code") == UNDER_REVIEW
VALID_PHONE = re.compile(r"\+\d{9,15}")


def normalize_phone(raw):
    """Return the number as +<digits>, or None if it isn't a usable phone number.

    DealApp returns "0" where it hides a number and an account id where it has none,
    and neither of those may end up looking like a phone.
    """
    # isdecimal also accepts Arabic digits, which int() then reads correctly.
    text = "".join(str(int(c)) if c.isdecimal() else c for c in str(raw or "")).strip()
    if re.search(r"[^\d\s\-()+]", text):
        return None
    digits = re.sub(r"\D", "", text)

    if digits.startswith("00"):
        digits = digits[2:]
    elif re.fullmatch(r"0[1-9]\d{8}", digits):
        # A number as it is dialled inside the country, a mobile (05…) or a landline (011…).
        digits = SAUDI_COUNTRY_CODE + digits[1:]
    elif re.fullmatch(r"5\d{8}", digits):
        digits = SAUDI_COUNTRY_CODE + digits
    elif digits.startswith("0"):
        # Another country's number without its code: there is no telling which country.
        return None
    # "+966 050 123 4567": the zero of the local form, kept after the country code.
    digits = re.sub(rf"^{SAUDI_COUNTRY_CODE}0(?=\d{{9}}$)", SAUDI_COUNTRY_CODE, digits)

    phone = f"+{digits}"
    return phone if VALID_PHONE.fullmatch(phone) else None


def phone_search_text(query):
    """What to look for in stored numbers when a search is a number typed the way it is said:
    "0501234567", "٠٥٠ ١٢٣ ٤٥٦٧" and "+966 50 123 4567" are all stored as "+966501234567", so
    the search is for the digits after the country code or the leading zero. None when the
    search isn't a number."""
    text = "".join(str(int(c)) if c.isdecimal() else c for c in str(query or "")).strip()
    if not text or re.search(r"[^\d\s\-()+]", text):
        return None
    digits = re.sub(r"\D", "", text)
    for prefix in ("00" + SAUDI_COUNTRY_CODE, SAUDI_COUNTRY_CODE, "0"):
        if digits.startswith(prefix):
            digits = digits[len(prefix):]
            break
    # A couple of digits would find every number there is.
    return digits if len(digits) >= 3 else None
