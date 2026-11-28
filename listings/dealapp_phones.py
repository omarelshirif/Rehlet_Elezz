"""Asking DealApp for one customer's number, the way its call and WhatsApp buttons do.

DealApp records each ask as this account contacting the request, and put the account under
review after about a hundred in a row, so this is for one request at a time, and an ask that
brought no number is still recorded as one of the day's (see phone_pulls).
"""
import httpx

from listings.management.commands.check_listings import DEALAPP_REQUEST_URL
from listings.management.commands.sync_requests import DEALAPP_CONTACT_URL, contact_method, get_random_headers
from listings.phone_pulls import counts_as_ask, record_ask
from listings.phones import normalize_phone
from listings.source_keys import DEALAPP, get_key

UNREACHABLE = "تعذر الاتصال بديل أب"


def _body(response):
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _refusal(response):
    """DealApp's own words for why, so the employee knows what to do about it."""
    error = _body(response).get("error")
    message = error.get("message") if isinstance(error, dict) else None
    return f"ديل أب: {message}" if message else f"ديل أب رفض الطلب ({response.status_code})"


def pull_request_phone(external_id):
    """(phone, "") when DealApp hands the number over, otherwise (None, why not)."""
    token = get_key(DEALAPP)
    if not token:
        return None, "مفتاح ديل أب غير محفوظ، أضفه من صفحة المزامنة"
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            # The request's own page says how the customer takes contact, which the platform doesn't store.
            page = client.get(DEALAPP_REQUEST_URL.format(external_id), headers=get_random_headers(token))
            if page.status_code != 200:
                return None, _refusal(page)
            details = _body(page).get("data")
            details = details if isinstance(details, dict) else {}
            if str(details.get("status") or "").upper().startswith("CLOSE"):
                return None, "الطلب مغلق في ديل أب"
            method = contact_method(details)
            if not method:
                return None, "العميل يقبل الشات فقط في ديل أب"
            reply = client.patch(
                DEALAPP_CONTACT_URL.format(external_id),
                json={"type": method, "source": {"page": "requestDetails", "request": external_id}},
                headers=get_random_headers(token),
            )
    except httpx.HTTPError:
        return None, UNREACHABLE
    data = _body(reply).get("data") if reply.status_code == 200 else None
    phone = normalize_phone(data.get("phone")) if isinstance(data, dict) else None
    if phone:
        return phone, ""
    if counts_as_ask(reply):
        # The button's ask is one of the day's too, and the hourly pass must not repeat it.
        record_ask(external_id)
    return None, _refusal(reply) if reply.status_code != 200 else "لم يُعِد ديل أب رقمًا صالحًا"
