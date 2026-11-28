"""Takes an advertiser's name, phone number or logo off a copy of a listing photo before the
photo is shown or sent to a customer. The original file is never touched: the cleaned copy is
saved beside it, and the photo's status says what was found, so any of it can be undone.

What it catches is writing the reader can read: a banner across the top or bottom is cut off,
writing in the middle of the photo is blurred, and a picture that is an advert rather than a
photo is hidden. A faint logo watermark with no readable writing stays."""
import io
import logging
import os
import re
from dataclasses import dataclass, field

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import DatabaseError
from PIL import Image, ImageDraw, ImageFilter

from .image_reader import ReaderUnavailable, read_photos
from .matcher import recount_advert_photos
from .models import PropertyImage

logger = logging.getLogger(__name__)

CLEAN, CLEANED, ADVERT = PropertyImage.CLEAN, PropertyImage.CLEANED, PropertyImage.ADVERT
# What never goes to a customer and is not shown on the site: an advert, and a photo the reader
# failed on twice. Nobody knows what is written on that one, and an employee can still open
# it and bring it back.
NOT_SHARED = frozenset(PropertyImage.NOT_SHOWN)

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_LETTERS = str.maketrans("أإآىة", "اااية")
# A phone, a licence or a commercial-register number: nine to fourteen digits once joined. A
# land parcel's id on a plan is longer than that.
_LONG_NUMBER = re.compile(r"(?<!\d)\d{9,14}(?!\d)")
_BETWEEN_DIGITS = re.compile(r"(?<=\d)[\s\-]+(?=\d)")
# A map's coordinates and a deed's areas are long numbers too, and nobody can be phoned on them.
_DECIMAL = re.compile(r"\d+\.\d+")
_ADDRESS = re.compile(r"[\w.]+@\w+\.\w+|(?<!\w)@[a-z_]\w{4,}|www\.|\w\.(?:sa|com|net|org)\b", re.I)
# Found anywhere in a line with its spaces taken out, however the reader split the words.
_NAME_PARTS = ("للعقارات", "العقاريه", "العقاري", "عقارات", "للتطوير", "للاستثمار", "realestate", "whatsapp")
# Only as whole words: "مكتب" is an office, "مكتبية" is office space.
_NAME_WORDS = {"مكتب", "مؤسسه", "شركه", "رخصه", "ترخيص", "فال", "للتواصل", "واتساب", "واتس"}
# The source sites' own watermarks, which are not the advertiser's and stay.
_PLATFORM_MARKS = {"aqar", "عقار", "deal", "ديل", "حراج", "wasalt"}
# Wasalt's watermark is its address, and the reader often gets its last letter wrong.
# Government sites too: a plot on the municipality's map is the property, not an advert.
_PLATFORM_ADDRESS = re.compile(r"\b(?:wasal\w\.com|aqar\.fm|haraj\.com(?:\.sa)?|dealapp\.sa|[\w.\-]+\.gov\.sa)\b")

EDGE_BAND = 0.25      # writing this close to the top or bottom is cut off with its strip
MAX_CUT = 0.42        # more than this much cut away, or...
MAX_BLURRED = 0.22    # ...this much blurred, and the picture is an advert, not a photo
MAX_LINES = 10        # a picture with this many lines of writing is an advert or a document
MAX_WRITING = 0.10    # and so is one with this much of it covered in writing
FLAT_SHARE = 0.6      # this much of a picture in one colour, and it is a card, not a photo
MIN_SIDE = 120        # a cut that leaves less than this many pixels leaves nothing worth showing
AQAR_BAR = (76, 76, 75)  # the grey Aqar pads a photo with, where it puts the advertiser's logo
BLACK_BAR = (4, 4, 4)    # what a phone screenshot is padded with


@dataclass
class Plan:
    status: str = CLEAN
    box: tuple = None            # (left, top, right, bottom) to keep
    blurs: list = field(default_factory=list)


def _plain(text):
    return text.translate(_DIGITS).translate(_LETTERS).lower()


def is_advertiser_text(text):
    """True for a line that says who the advertiser is or how to reach them."""
    plain = _PLATFORM_ADDRESS.sub(" ", _plain(text))
    for number in _LONG_NUMBER.findall(_BETWEEN_DIGITS.sub("", _DECIMAL.sub(" ", plain))):
        # A railing or a row of windows reads as one digit over and over.
        if max(number.count(digit) for digit in set(number)) < len(number) * 0.7:
            return True
    if _ADDRESS.search(plain):
        return True
    squeezed = plain.replace(" ", "")
    if any(part in squeezed for part in _NAME_PARTS):
        return True
    return not _NAME_WORDS.isdisjoint(re.findall(r"\w+", plain))


def is_platform_mark(text):
    """The source site's own watermark, or a scrap too short to be writing."""
    plain = _plain(text)
    letters = re.sub(r"[\W\d_]", "", plain)
    return len(letters) < 4 or not _PLATFORM_MARKS.isdisjoint(re.findall(r"\w+", plain))


def merged(lines):
    """The same line read twice, once by each language's reader, as one line with both readings."""
    result = []
    for line in lines:
        box = tuple(line["box"])
        for other in result:
            held = other["box"]
            shared = (max(min(box[2], held[2]) - max(box[0], held[0]), 0)
                      * max(min(box[3], held[3]) - max(box[1], held[1]), 0))
            smaller = min(_area(box), _area(held))
            if smaller and shared > smaller * 0.5:
                other["text"] += " | " + line["text"]  # not a space: two numbers must not read as one
                other["box"] = (min(box[0], held[0]), min(box[1], held[1]), max(box[2], held[2]), max(box[3], held[3]))
                break
        else:
            result.append({"text": line["text"], "box": box})
    return result


def _area(box):
    return max(box[2] - box[0], 0) * max(box[3] - box[1], 0)


def plan_for(lines, width, height, frame=None, logo_bar=False):
    """What to do to a width x height photo given the `lines` of writing on it. `frame` is the
    photo inside any padding bars, and `logo_bar` says one of those bars is Aqar's grey one,
    which goes whether or not anything else is found."""
    whole = (0, 0, width, height)
    left, top, right, bottom = frame or whole
    plan = Plan(box=whole)
    lines = [line for line in merged(lines) if line["box"][3] > top and line["box"][1] < bottom
             and line["box"][2] > left and line["box"][0] < right]
    hits = [line["box"] for line in lines if is_advertiser_text(line["text"])]
    if not hits:
        if logo_bar:
            plan.status, plan.box = CLEANED, (left, top, right, bottom)
        return plan
    tall = bottom - top
    pad = round(tall * 0.02)
    new_top, new_bottom, middle = top, bottom, []
    for box in hits:
        centre = (box[1] + box[3]) / 2
        if centre < top + tall * EDGE_BAND:
            new_top = max(new_top, box[3] + pad)
        elif centre > bottom - tall * EDGE_BAND:
            new_bottom = min(new_bottom, box[1] - pad)
        else:
            middle.append(box)
    # Whatever else is written in a strip that goes, goes with it: a second line of the same banner.
    grew = True
    while grew:
        grew = False
        for line in lines:
            box = line["box"]
            if top < new_top < box[3] + pad and box[1] < new_top + pad and box[3] < top + tall * 0.4:
                new_top, grew = box[3] + pad, True
            if bottom > new_bottom > box[1] - pad and box[3] > new_bottom - pad and box[1] > bottom - tall * 0.4:
                new_bottom, grew = box[1] - pad, True
    middle = [box for box in middle if box[3] > new_top and box[1] < new_bottom]
    # A sign or a stamp is several lines: the ones touching a caught line go too.
    grew = True
    while grew:
        grew = False
        for line in lines:
            box = line["box"]
            if box in middle or box[3] <= new_top or box[1] >= new_bottom:
                continue
            for hit in middle:
                reach = (hit[3] - hit[1]) * 1.2
                if box[1] < hit[3] + reach and box[3] > hit[1] - reach and box[0] < hit[2] + reach and box[2] > hit[0] - reach:
                    middle.append(box)
                    grew = True
                    break
    kept_tall = new_bottom - new_top
    written = [line["box"] for line in lines if not is_platform_mark(line["text"])]
    if (
        kept_tall < tall * (1 - MAX_CUT)
        or min(kept_tall, right - left) < MIN_SIDE
        or len(written) >= MAX_LINES
        or sum(map(_area, written)) > MAX_WRITING * (right - left) * tall
        or sum(map(_area, middle)) > MAX_BLURRED * (right - left) * max(kept_tall, 1)
    ):
        plan.status = ADVERT
        return plan
    plan.status = CLEANED
    plan.box = (left, new_top, right, new_bottom)
    plan.blurs = middle
    return plan


def frame_of(picture):
    """(the photo inside its padding bars, whether one of the bars is Aqar's grey one). Aqar pads
    with grey and puts the advertiser's logo on the padding; a phone screenshot pads with black."""
    width, height = picture.size
    small = picture.convert("RGB").resize((max(width // 4, 1), max(height // 4, 1)))
    cells = small.load()
    wide, tall = small.size

    def depths(colour, tolerance, share):
        def matches(x, y):
            pixel = cells[x, y]
            return all(abs(pixel[channel] - colour[channel]) <= tolerance for channel in range(3))

        def depth(count, length, at):
            deep = 0
            while deep < count // 2 and sum(matches(*at(deep, along)) for along in range(length)) >= length * share:
                deep += 1
            return deep

        found = (
            (depth(wide, tall, lambda deep, along: (deep, along)), wide),
            (depth(tall, wide, lambda deep, along: (along, deep)), tall),
            (depth(wide, tall, lambda deep, along: (wide - 1 - deep, along)), wide),
            (depth(tall, wide, lambda deep, along: (along, tall - 1 - deep)), tall),
        )
        return [cut if cut >= limit * 0.03 else 0 for cut, limit in found]

    grey = depths(AQAR_BAR, 8, 0.7)
    black = depths(BLACK_BAR, 10, 0.97)
    cuts = [max(pair) for pair in zip(grey, black)]
    # A quarter-size cell is four pixels: one more cell in, so no sliver of the bar is left.
    box = (
        (cuts[0] + 1) * 4 if cuts[0] else 0, (cuts[1] + 1) * 4 if cuts[1] else 0,
        width - (cuts[2] + 1) * 4 if cuts[2] else width, height - (cuts[3] + 1) * 4 if cuts[3] else height,
    )
    return box, any(grey)


def cleaned_copy(picture, plan):
    """A new picture with the plan's blurs and cut applied; the one given is left as it was."""
    result = picture.convert("RGB")
    for box in plan.blurs:
        tall = box[3] - box[1]
        # Well past the line itself: on a sign the reader often gets the office's name and
        # misses the number under it, or the other way round.
        up_down = max(round(tall * 2.5), 12)
        sideways = max(tall, round((box[2] - box[0]) * 0.3), 8)
        area = (
            max(box[0] - sideways, 0), max(box[1] - up_down, 0),
            min(box[2] + sideways, result.width), min(box[3] + up_down, result.height),
        )
        patch = result.crop(area)
        # Down to a few blocks and back up: nothing of the letters survives, only the colours.
        blocks = (max(patch.width // max(tall * 2, 16), 2), max(patch.height // max(tall * 2, 16), 2))
        smooth = patch.resize(blocks, Image.BILINEAR).resize(patch.size, Image.BICUBIC)
        mask = Image.new("L", patch.size, 0)
        edge = max(tall // 4, 3)
        ImageDraw.Draw(mask).rectangle((edge, edge, patch.width - edge, patch.height - edge), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(edge / 2))
        result.paste(smooth, area[:2], mask)
    return result.crop(plan.box)


def is_flat_graphic(picture):
    """True for a card or a logo on a plain background: most of it is one colour, which no
    photo of a room or a building is."""
    small = picture.convert("RGB").resize((64, 64))
    shades = {}
    for red, green, blue in small.getdata():
        shade = (red >> 4, green >> 4, blue >> 4)
        shades[shade] = shades.get(shade, 0) + 1
    return max(shades.values()) >= 64 * 64 * FLAT_SHARE


def _our_own(text):
    """Our own name on our own photo is not an advertiser's."""
    ours = " ".join(_plain(settings.AGENCY_NAME).split()[:2])
    return bool(ours) and ours in _plain(text)


def check_images(images, workers=1):
    """Reads each photo, saves a cleaned copy where one is needed and records the outcome on
    the row. Raises ReaderUnavailable, leaving every row as it was, when nothing could be read."""
    images = list(images)
    paths = []
    for image in images:
        try:
            paths.append(image.image.path)
        except (ValueError, NotImplementedError) as error:
            raise ReaderUnavailable("the photos are not files on this PC") from error
    readings = _read_again(paths, read_photos(paths, workers))
    adverts_changed = set()
    for image, path, lines in zip(images, paths, readings):
        before = image.clean_status
        image.clean_status = _check_one(image, path, lines)
        # Whatever moves a photo into or out of the hidden ones changes its listing's count of them.
        if not NOT_SHARED.isdisjoint((before, image.clean_status)):
            adverts_changed.add(image.property_id)
    try:
        PropertyImage.objects.bulk_update(images, ["clean_status", "cleaned_image"])
    except DatabaseError:
        # Nothing was recorded, so the copies just saved belong to no photo: none is left behind.
        for image in images:
            if image.cleaned_image:
                image.cleaned_image.delete(save=False)
        raise
    recount_advert_photos(adverts_changed)
    return images


def _read_again(paths, readings):
    """One more try, by itself, for each photo the reader couldn't open: a reader that choked
    once among two hundred photos often reads the same one fine alone. What fails twice is
    recorded as unreadable, and is then kept out of what is sent (see ready_to_share)."""
    readings = list(readings)
    failed = [index for index, lines in enumerate(readings) if lines is None]
    if not failed:
        return readings
    try:
        retried = read_photos([paths[index] for index in failed])
    except ReaderUnavailable:
        return readings
    if len(retried) == len(failed):
        for index, lines in zip(failed, retried):
            readings[index] = lines
    return readings


def _check_one(image, path, lines):
    if lines is None:
        return PropertyImage.UNREADABLE
    try:
        with Image.open(path) as picture:
            picture.load()
            frame, logo_bar = frame_of(picture)
            lines = [line for line in lines if not _our_own(line["text"])]
            plan = plan_for(lines, picture.width, picture.height, frame, logo_bar)
            if plan.status != CLEANED:
                return plan.status
            if plan.blurs and is_flat_graphic(picture):
                return ADVERT  # an office's logo card: blurring its name leaves nothing to show
            buffer = io.BytesIO()
            cleaned_copy(picture, plan).save(buffer, "JPEG", quality=90)
    except (OSError, ValueError, Image.DecompressionBombError):
        return PropertyImage.UNREADABLE
    name = os.path.splitext(os.path.basename(path))[0] + "-clean.jpg"
    image.cleaned_image.save(name, ContentFile(buffer.getvalue()), save=False)
    return CLEANED


def ready_to_share(images):
    """The photos as they may go to a customer: any not checked yet is checked now, and adverts
    and photos that couldn't be read are left out. When the reader can't run at all, the
    unchecked ones go as they are: the customer still gets the listing."""
    images = list(images)
    unchecked = [image for image in images if image.clean_status == PropertyImage.UNCHECKED]
    if unchecked and settings.IMAGE_CLEANING_ENABLED:
        try:
            check_images(unchecked)
        except ReaderUnavailable as error:
            logger.warning("Photos sent unchecked, the text reader is unavailable: %s", error)
    return [image for image in images if image.clean_status not in NOT_SHARED]
