"""One format for phone numbers, so a customer isn't duplicated by how a number is typed."""
import re

SAUDI_COUNTRY_CODE = "966"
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
    elif re.fullmatch(r"05\d{8}", digits):
        digits = SAUDI_COUNTRY_CODE + digits[1:]
    elif re.fullmatch(r"5\d{8}", digits):
        digits = SAUDI_COUNTRY_CODE + digits

    phone = f"+{digits}"
    return phone if VALID_PHONE.fullmatch(phone) else None
