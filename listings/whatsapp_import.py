"""Reads WhatsApp chat exports: customers offering a property, or asking for one.

An export is a .zip (or the folder it unzips to) holding the chat as text and, when exported
with media, the photos. The Windows app exports text only, so its photos are saved by hand:
either next to the export as they're named ("WhatsApp Image <date> at <time>.jpeg", paired with
the message sent at that second), or in a folder named like the export (all for that chat).
Only the customer's own messages and photos count: ours in the same chat are offers we sent.
"""
import hashlib
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from listings.matcher import norm_text
from listings.phones import normalize_phone
from listings.videos import MAX_VIDEO_BYTES, VIDEO_EXTENSIONS, video_problem

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGES = 20
MAX_IMAGE_BYTES = 10 * 1024 * 1024
OWN_LABELS = {"you", "أنت", "انت"}

# Invisible direction marks WhatsApp puts around names, numbers and attachments.
MARKS = re.compile("[‎‏‪-‮⁦-⁩﻿]")
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
# [11/12/26, 8:47:18 PM] Name: text   (iPhone, and the Windows app)
BRACKET_LINE = re.compile(r"^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s*(\d{1,2}:\d{2}(?::\d{2})?(?:[\s ]?[AaPp][Mm])?)\]\s*(.*)$")
# 12/11/2026, 22:16 - Name: text   (Android)
DASH_LINE = re.compile(r"^(\d{1,2}/\d{1,2}/\d{2,4}),?\s+(\d{1,2}:\d{2}(?:[\s ]?[AaPp][Mm])?)\s+-\s+(.*)$")
ATTACHED = re.compile(r"<attached:\s*([^>]+)>|([\w\-.]+\.(?:jpe?g|png|webp|heic|mp4|opus))\s*\((?:file attached|ملف مرفق)\)", re.I)
PHONE_IN_TEXT = re.compile(r"(?:\+|00)?\d[\d\s\-]{7,}\d")
MAP_LINK = re.compile(r"https?://(?:maps\.app\.goo\.gl|goo\.gl/maps|(?:www\.)?google\.[a-z.]+/maps|maps\.google\.[a-z.]+)\S*", re.I)

TYPE_WORDS = [
    ("أرض", ("ارض", "اراضي", "قطعه")),
    ("فيلا", ("فيلا", "فيله", "فله", "فلل")),
    ("شقة", ("شقه", "شقق", "استديو", "استوديو")),
    ("دور", ("دور ",)),
    ("عمارة", ("عماره", "عمائر")),
    ("محل", ("محل", "محلات", "معرض")),
    ("استراحة", ("استراحه", "شاليه")),
    ("مزرعة", ("مزرعه",)),
]
FACADES = ("شمالية شرقية", "شمالية غربية", "جنوبية شرقية", "جنوبية غربية", "شمالية", "جنوبية", "شرقية", "غربية")


@dataclass
class Message:
    when: str
    sender: str
    text: str = ""
    attachments: list = field(default_factory=list)
    # Photos and videos a text-only export left out ("<image omitted>"), to pair with saved copies by time.
    omitted: dict = field(default_factory=dict)

    def times(self):
        """When it was sent. Day and month order follows the phone's language, so both readings."""
        date, _, clock = self.when.partition(" ")
        found = set()
        for day_first in (False, True):
            parts = date.split("/")
            if len(parts) != 3:
                break
            month, day = (parts[1], parts[0]) if day_first else (parts[0], parts[1])
            year = parts[2] if len(parts[2]) == 4 else f"20{parts[2]}"
            for fmt in ("%Y-%m-%d %I:%M:%S %p", "%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
                try:
                    found.add(datetime.strptime(f"{year}-{month}-{day} {clock.replace(chr(0x202f), ' ').upper()}", fmt))
                    break
                except ValueError:
                    continue
        return found


# "WhatsApp Image 2026-11-12 at 10.16.35 PM (1).jpeg", "WhatsApp Video … .mp4": saved from the Windows app.
SAVED_MEDIA = re.compile(
    r"^WhatsApp (Image|Video) (\d{4}-\d{2}-\d{2}) at (\d{1,2})\.(\d{2})\.(\d{2})\s*([AP]M)?(?: \(\d+\))?\.\w+$", re.I
)
OMITTED = {
    "image": re.compile(r"<(?:image omitted|تم استبعاد الصورة|الصورة محذوفة)>", re.I),
    "video": re.compile(r"<(?:video omitted|تم استبعاد الفيديو|الفيديو محذوف)>", re.I),
}
SAVED_MEDIA_SLACK = timedelta(seconds=2)


def media_kind(name):
    lowered = (name or "").lower()
    if lowered.endswith(IMAGE_EXTENSIONS):
        return "image"
    if lowered.endswith(VIDEO_EXTENSIONS):
        return "video"
    return None


def _fits(kind, size):
    return size <= (MAX_IMAGE_BYTES if kind == "image" else MAX_VIDEO_BYTES)


def saved_media(name):
    """(kind, when it was sent) for a photo or video saved from the Windows app, else None."""
    match = SAVED_MEDIA.match(name)
    if not match or media_kind(name) != match.group(1).lower():
        return None
    kind, date, hour, minute, second, half = match.groups()
    clock = f"{hour}:{minute}:{second}" + (f" {half.upper()}" if half else "")
    try:
        when = datetime.strptime(f"{date} {clock}", "%Y-%m-%d %I:%M:%S %p" if half else "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return kind.lower(), when


@dataclass
class Chat:
    name: str
    customer_label: str
    phone: str | None
    messages: list
    images: dict  # file name -> bytes, photos and videos, from the export or saved beside it
    loose_images: list  # names of photos and videos from the folder named like the export


def _clean(text):
    return MARKS.sub("", text or "").translate(ARABIC_DIGITS)


def contact_label(path):
    """The chat's other side, from the export's name: '+966 55 408 1823', 'WhatsApp Chat - Ali'."""
    stem = Path(path).stem if Path(path).suffix.lower() == ".zip" else Path(path).name
    for prefix in ("WhatsApp Chat - ", "WhatsApp Chat with ", "محادثة واتساب مع "):
        if stem.startswith(prefix):
            stem = stem[len(prefix):]
    return _clean(stem).strip()


def parse_messages(text):
    messages = []
    for raw in _clean(text).splitlines():
        line = raw.strip("\r")
        head = BRACKET_LINE.match(line) or DASH_LINE.match(line)
        if head:
            when = f"{head.group(1)} {head.group(2)}"
            rest = head.group(3).lstrip("- ")
            sender, sep, body = rest.partition(": ")
            if not sep or len(sender) > 60:
                messages.append(Message(when, "", rest))  # WhatsApp's own notices
                continue
            messages.append(Message(when, sender.strip(), body))
        elif messages:
            messages[-1].text += "\n" + line
    for message in messages:
        for match in ATTACHED.finditer(message.text):
            message.attachments.append((match.group(1) or match.group(2)).strip())
        text = ATTACHED.sub("", message.text)
        for kind, pattern in OMITTED.items():
            message.omitted[kind] = len(pattern.findall(text))
            text = pattern.sub("", text)
        message.text = text.replace("[Forwarded]", "").strip()
    return messages


def pair_saved_media(messages, sender, folder, images):
    """Photos and videos saved from the Windows app into the export's folder go with the
    customer's message that left one of that kind out at the same second, one file per gap."""
    if not folder.is_dir():
        return
    waiting = [m for m in messages if m.sender == sender and any(m.omitted.values())]
    room = {(id(m), kind): count for m in waiting for kind, count in m.omitted.items()}
    for item in sorted(folder.iterdir()):
        saved = saved_media(item.name)
        if saved is None or not _fits(saved[0], item.stat().st_size):
            continue
        kind, taken = saved
        for message in waiting:
            if room[(id(message), kind)] and any(abs(sent - taken) <= SAVED_MEDIA_SLACK for sent in message.times()):
                images[item.name] = item.read_bytes()
                message.attachments.append(item.name)
                room[(id(message), kind)] -= 1
                break


def read_chat(path):
    """Reads one export: a .zip, or a folder holding the chat's .txt."""
    path = Path(path)
    texts, images = [], {}
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                name = Path(info.filename).name
                if name.lower().endswith(".txt"):
                    texts.append((name, archive.read(info).decode("utf-8", errors="replace")))
                elif media_kind(name) and _fits(media_kind(name), info.file_size):
                    images[name] = archive.read(info)
        beside = path.with_suffix("")
    else:
        for item in sorted(path.iterdir()):
            if item.suffix.lower() == ".txt":
                texts.append((item.name, item.read_text(encoding="utf-8", errors="replace")))
        beside = path
    if not texts:
        raise ValueError("مفيش ملف محادثة .txt جوه التصدير")
    # The iPhone names it _chat.txt; prefer it over any other text file inside.
    texts.sort(key=lambda pair: (pair[0] != "_chat.txt", pair[0] != "chat.txt"))
    messages = parse_messages(texts[0][1])

    loose = []
    if beside.is_dir():
        for item in sorted(beside.iterdir()):
            kind = media_kind(item.name)
            if kind and _fits(kind, item.stat().st_size) and item.name not in images:
                images[item.name] = item.read_bytes()
                loose.append(item.name)

    label = contact_label(path)
    senders = Counter(m.sender for m in messages if m.sender)
    others = [s for s in senders if s.lower() not in OWN_LABELS]
    if label not in senders and len(others) == 1:
        label = others[0]
    pair_saved_media(messages, label, path.parent, images)
    digits = re.sub(r"\D", "", label)
    phone = normalize_phone(label) if 9 <= len(digits) <= 15 else None
    return Chat(path.name, label, phone, messages, images, loose)


def customer_messages(chat):
    return [m for m in chat.messages if m.sender == chat.customer_label]


# ---- what a message says -------------------------------------------------------------

def _number(text):
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def find_type(text):
    words = norm_text(text)
    for label, spellings in TYPE_WORDS:
        if any(norm_text(spelling) in words for spelling in spellings):
            return label
    return ""


def find_purpose(text):
    words = norm_text(text)
    if any(word in words for word in ("للايجار", "ايجار", "تاجير", "استئجار")):
        return "للإيجار"
    if any(word in words for word in ("للبيع", "بيع", "شراء", "سوم")):
        return "للبيع"
    return ""


def find_districts(text, known):
    """Known district names in the text, longest first so 'النرجس' doesn't hide 'النرجس الشرقي'."""
    words = f" {norm_text(text)} "
    found = []
    for name in sorted(known, key=len, reverse=True):
        key = norm_text(name)
        if key and f" {key} " in words.replace("حي ", " ") and not any(key in norm_text(f) for f in found):
            found.append(name)
    # Those written after "حي" first: that's the property's own district.
    return sorted(found, key=lambda name: f"حي {norm_text(name)}" not in words)


def find_area(text):
    match = re.search(r"المساح[ةه]\s*[:：]?\s*([\d.,]+)", text) or re.search(r"([\d.,]+)\s*(?:م²|م2|متر مربع|م\b)", text)
    value = _number(match.group(1)) if match else None
    return value if value and 10 <= value <= 10_000_000 else None


def find_facade(text):
    match = re.search(r"واجه[ةه]\s*[:：]?\s*(" + "|".join(FACADES) + ")", text)
    return match.group(1) if match else ""


def find_street_width(text):
    match = re.search(r"عرض\s*الشارع\s*[:：]?\s*(\d{1,3})", text) or re.search(r"شارع\s*(\d{1,3})\b", text)
    return int(match.group(1)) if match else None


def find_plan(text):
    match = re.search(r"مخطط\s*(?:رقم)?\s*[:：]?\s*(\d{2,6})", text)
    return match.group(1) if match else ""


def find_plot(text):
    match = re.search(r"قطع[ةه]\s*(?:رقم)?\s*[:：]?\s*(\d{1,5})", text)
    return match.group(1) if match else ""


def find_price(text):
    """The asking price in riyals. 'حد ٤٢٠' (the owner's limit, in thousands) wins over a
    written price, since it's what they finally said; a bid ('سوم') is never the price."""
    limit = re.search(r"(?:حد|الحد|آخر سعر|اخر سعر|نهاية)\s*[:：]?\s*([\d.,]+)\s*(الف|ألف|مليون)?", text)
    if limit:
        value = _number(limit.group(1))
        if value:
            unit = limit.group(2) or ""
            if "مليون" in unit:
                return int(value * 1_000_000)
            return int(value * 1000) if value < 10_000 else int(value)
    for match in re.finditer(r"([\d.,]+)\s*(مليون|الف|ألف)?\s*(?:ريال|ر\.س|﷼|SAR)", text):
        value = _number(match.group(1))
        if not value:
            continue
        unit = match.group(2) or ""
        value = value * 1_000_000 if "مليون" in unit else value * 1000 if unit else value
        if value >= 1000:
            return int(value)
    match = re.search(r"السعر[^\d\n]{0,20}([\d.,]+)", text)
    value = _number(match.group(1)) if match else None
    return int(value) if value and value >= 1000 else None


def without_phones(text):
    """The text with no numbers to reach the customer directly."""
    lines = [line for line in text.splitlines() if "📞" not in line and "☎" not in line]
    return PHONE_IN_TEXT.sub("", "\n".join(lines)).strip()


# The owner's bids and bottom price, and the sender's office: not for the public listing.
PRIVATE_LINE = re.compile(
    r"(?:^|\s)(?:سوم|السوم|حد|الحد|صافي|اخر سعر|آخر سعر|نهايته?)(?:\s|$)|🏢|مكتب|للتسويق العقاري|الاستثمار العقاري"
)


def public_description(text):
    """The offer as our site can show it: no phone numbers, no office name, no negotiation."""
    kept = [line for line in without_phones(text).splitlines() if not PRIVATE_LINE.search(line)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def _looks_like_offer(text, known):
    hints = [find_price(text), find_area(text), find_districts(text, known), find_type(text), find_plan(text)]
    return sum(1 for hint in hints if hint) >= 2


# ---- offers -----------------------------------------------------------------------------

@dataclass
class Offer:
    key: str
    texts: list
    images: list
    map_link: str = ""

    def details(self, known):
        text = "\n".join(self.texts)
        districts = find_districts(text, known)
        property_type = find_type(text)
        purpose = find_purpose(text) or "للبيع"
        plot = find_plot(text)
        description = public_description("\n\n".join(self.texts))
        if plot and f"قطعة رقم {plot}" not in description:
            description += f"\n\nقطعة رقم {plot}"
        price = find_price(text)
        return {
            "property_type": property_type,
            "purpose": purpose,
            "district": districts[0] if districts else "",
            "area": find_area(text),
            "facade": find_facade(text),
            "street_width": find_street_width(text),
            "plan_number": find_plan(text),
            "price_display": f"{price:,}" if price else "",
            "location_url": self.map_link,
            "description": description,
        }


def find_offers(chat, known):
    """The properties the customer offered: a message that reads like one starts an offer, and
    later details about the same district (or none) add to it. Their photos go with the offer
    they follow; photos sent before any offer go with the first."""
    offers, before, current = [], [], None
    for message in customer_messages(chat):
        text = message.text
        if text and _looks_like_offer(text, known):
            districts = find_districts(text, known)
            same = current and (not districts or districts[0] in find_districts("\n".join(current.texts), known))
            if same:
                current.texts.append(text)
            else:
                digest = hashlib.sha1(norm_text(text).encode()).hexdigest()[:12]
                current = Offer(key=digest, texts=[text], images=[])
                offers.append(current)
        elif text and current and MAP_LINK.search(text) and not current.map_link:
            current.map_link = MAP_LINK.search(text).group(0)
        elif text and MAP_LINK.search(text) and not current:
            before.append(("map", MAP_LINK.search(text).group(0)))
        for name in message.attachments:
            if name not in chat.images:
                continue
            if current:
                current.images.append(name)
            else:
                before.append(("image", name))
    if offers:
        first = offers[0]
        for kind, value in before:
            if kind == "image":
                first.images.insert(0, value)
            elif not first.map_link:
                first.map_link = value
        if chat.loose_images and len(offers) == 1:
            first.images.extend(name for name in chat.loose_images if name not in first.images)
    return offers


def usable_videos(chat, names, limit):
    """(name, bytes) for the videos among these names that a listing can take."""
    usable = []
    for name in names:
        data = chat.images.get(name)
        if data and media_kind(name) == "video" and not video_problem(name, len(data), data[:16]):
            usable.append((name, data))
            if len(usable) == limit:
                break
    return usable


def usable_images(chat, names):
    """(name, bytes) for photos Pillow can read in a format the site shows, up to the limit."""
    usable = []
    for name in names:
        data = chat.images.get(name)
        if not data:
            continue
        try:
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in ALLOWED_IMAGE_FORMATS:
                    continue
        except (UnidentifiedImageError, OSError):
            continue
        usable.append((name, data))
        if len(usable) == MAX_IMAGES:
            break
    return usable


# ---- requests ---------------------------------------------------------------------------

def find_request(chat, known):
    """What a customer asking for a property wants, from their own messages; None if unclear."""
    text = "\n".join(m.text for m in customer_messages(chat) if m.text)
    property_type, districts = find_type(text), find_districts(text, known)
    if not property_type and not districts:
        return None
    price = find_price(text)
    if not price:
        # "بحدود 24" / "ميزانيتي 24 الف": a budget in thousands.
        match = re.search(r"(?:بحدود|حدود|ميزاني[تة]ي?|حدي)\s*[:：]?\s*([\d.,]+)\s*(الف|ألف|مليون)?", text)
        value = _number(match.group(1)) if match else None
        if value:
            unit = (match.group(2) or "")
            price = int(value * 1_000_000) if "مليون" in unit else int(value * 1000) if value < 10_000 else int(value)
    return {
        "property_type": property_type,
        "purpose": find_purpose(text) or "للبيع",
        "district": " - ".join(districts),
        "area": f"{int(find_area(text))} م²" if find_area(text) else "",
        "max_price": price,
        "staff_notes": without_phones(text),
    }


def masked(phone):
    return f"…{phone[-4:]}" if phone else "بدون رقم"


def chat_paths(folder):
    """Every export in a folder: the .zip files, and unzipped folders holding a .txt."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    paths = sorted(folder.glob("*.zip"))
    zipped = {p.with_suffix("").name for p in paths}
    for item in sorted(folder.iterdir()):
        if item.is_dir() and item.name not in zipped and any(item.glob("*.txt")):
            paths.append(item)
    return paths

