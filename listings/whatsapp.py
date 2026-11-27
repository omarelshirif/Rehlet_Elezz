"""The WhatsApp message a customer gets about the listings that fit their request.

The platform only fills the message in; an employee presses send in WhatsApp Web, so it goes
out from the agency number signed in on this PC.
"""
import re
import urllib.parse

from django.conf import settings

# What the request sync names a customer whose source gave no name.
UNKNOWN_CUSTOMER_NAME = "عميل غير معروف"
# More than this in one message is hard to read, and makes a link too long for WhatsApp Web.
MAX_LISTINGS_PER_MESSAGE = 5
DEALAPP_ID = re.compile(r"[0-9a-f]{24}")


def greeting(customer):
    """By name when the source gave one; nobody is greeted as "unknown customer"."""
    name = (customer.name or "").strip()
    known = name and name != UNKNOWN_CUSTOMER_NAME
    return f"السلام عليكم ورحمة الله، {name}" if known else "السلام عليكم ورحمة الله"


def request_source(request):
    """Where the customer asked, so a message from a number they don't know makes sense."""
    return " على ديل أب" if DEALAPP_ID.fullmatch(request.external_id or "") else ""


def listing_rows(prop):
    """Only what's known, so a listing with no area doesn't say "غير محدد" to a customer."""
    from .matcher import rent_period_of

    period_note = {"daily": " يوميًا", "monthly": " شهريًا", "annual": " سنويًا"}.get(rent_period_of(prop), "")
    price = prop.price_display
    price_text = f"{price} ر.س{period_note}" if price and price != "0" else "عند التواصل"
    area_text = f"{float(prop.area):,.2f}".rstrip("0").rstrip(".") + " م²" if prop.area else None
    return "\n".join(
        f"{label}: {value}"
        for label, value in (
            ("🏠 نوع العقار", prop.property_type),
            ("🎯 الغرض", prop.purpose if prop.purpose != "غير محدد" else None),
            ("📍 الموقع", prop.address or " - ".join(filter(None, (prop.district, prop.city)))),
            ("📏 المساحة", area_text),
            ("🛏️ الغرف", prop.rooms),
            ("🚿 دورات المياه", prop.bathrooms),
            ("💰 السعر", price_text),
            ("🗺️ الموقع على الخريطة", prop.location_url if (prop.location_url or "").startswith("http") else None),
            ("🔗 التفاصيل والصور", public_page(prop)),
        )
        if value
    )


def public_page(prop):
    """The listing's page, only from a public site: a customer can't open an address on this PC."""
    host = urllib.parse.urlparse(settings.FRONTEND_URL).hostname or ""
    return None if host in ("localhost", "127.0.0.1", "::1") else f"{settings.FRONTEND_URL}/properties/{prop.pk}"


def message_for(request, properties, follow_up=False):
    """One message for the customer about these listings. The same for every customer: only the
    name and the listings' details change. A follow-up carries on from a message already sent,
    without greeting again."""
    blocks = [listing_rows(prop) for prop in properties]
    several = len(blocks) > 1
    if several:
        blocks = [f"*{number}.*\n{block}" for number, block in enumerate(blocks, start=1)]
    listings = "\n\n".join(blocks)
    found = "وجدنا عقارات مناسبة لك" if several else "وجدنا عقارًا مناسبًا لك"
    if follow_up:
        opening = "وهذه عقارات أخرى مناسبة لطلبك:" if several else "وهذا عقار آخر مناسب لطلبك:"
    else:
        opening = (
            f"{greeting(request.customer)}\n\n"
            f"معك {settings.AGENCY_NAME}. بناءً على طلبك{request_source(request)}، {found}:"
        )
    return (
        f"{opening}\n\n"
        f"{listings}\n\n"
        f"هل ترغب في معرفة المزيد أو تحديد موعد للمعاينة؟\n\n"
        # The mark keeps the + on the left inside right-to-left text.
        f"للتواصل: ‎{settings.AGENCY_PHONE}"
    )


def send_link(phone, message):
    """WhatsApp Web with the message filled in, or None for a customer with no number."""
    if not phone:
        return None
    return f"https://web.whatsapp.com/send?phone={phone.lstrip('+')}&text={urllib.parse.quote(message)}"
