import io
import shutil
import tempfile
import zipfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from PIL import Image

from listings.models import Customer, Property, PropertyRequest
from listings.whatsapp_import import find_price, parse_messages, public_description, read_chat, find_offers

KNOWN = {"الخير", "النرجس", "قرطبة", "الملقا"}

LISTING = (
    "🔴 فرصة للبيع – حي الخير\n📐 المساحة: 387.5م²\n🧭 الواجهة: جنوبية\n🛣️ عرض الشارع: 20م\n"
    "💰 السعر المطلوب: 420,000 ريال\n🏢 مكتب المثال العقاري\n📞 0554081823"
)
IPHONE_CHAT = (
    "[11/12/26, 8:47:48 PM] You: السلام عليكم\n"
    "[11/12/26, 8:48:00 PM] You: ‎<attached: 00000001-PHOTO-ours.jpg>\n"
    "[11/12/26, 8:49:50 PM] +966 55 408 1823: ‎<attached: 00000002-PHOTO-before.jpg>\n"
    f"[11/12/26, 10:16:00 PM] +966 55 408 1823: {LISTING}\n"
    "[11/12/26, 10:16:10 PM] +966 55 408 1823: ‎<attached: 00000003-PHOTO-after.jpg>\n"
    "[11/12/26, 10:16:20 PM] +966 55 408 1823: https://maps.app.goo.gl/abc\n"
    "[11/12/26, 10:16:30 PM] +966 55 408 1823: في مخطط الخير رقم المخطط 3482 قطعة رقم 22\n"
    "سوم ٤٠٠ حد ٤٢٠ صافي\n"
)


def jpeg():
    out = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(out, "JPEG")
    return out.getvalue()


def make_zip(folder, name, chat, photos=()):
    path = Path(folder) / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("_chat.txt", chat)
        for photo in photos:
            archive.writestr(photo, jpeg())
    return path


class ParsingTests(SimpleTestCase):
    def test_reads_each_export_format(self):
        android = "12/11/2026, 22:16 - Ali: مطلوب شقة\nفي النرجس\n12/11/2026, 22:17 - You: تمام"
        desktop = "[11/12/26, 8:47:18 PM] - Messages are end-to-end encrypted.\n[11/12/26, 8:47:48 PM] You: hi"
        self.assertEqual([(m.sender, m.text) for m in parse_messages(android)], [("Ali", "مطلوب شقة\nفي النرجس"), ("You", "تمام")])
        self.assertEqual([m.sender for m in parse_messages(desktop)], ["", "You"])
        self.assertEqual(parse_messages(IPHONE_CHAT)[2].attachments, ["00000002-PHOTO-before.jpg"])

    def test_price_takes_the_owners_limit_and_never_the_bid(self):
        self.assertEqual(find_price("السعر 420,000 ريال"), 420000)
        self.assertEqual(find_price("سوم ٤٠٠ حد ٤٢٠ صافي".translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))), 420000)
        self.assertEqual(find_price("السعر 1.5 مليون ريال"), 1500000)
        self.assertIsNone(find_price("سوم 400"))

    def test_public_description_keeps_out_phones_offices_and_negotiation(self):
        text = public_description(LISTING + "\nسوم 400 حد 420 صافي\nقطعة رقم 22")
        for private in ("0554081823", "مكتب", "سوم", "صافي"):
            self.assertNotIn(private, text)
        self.assertIn("قطعة رقم 22", text)
        self.assertIn("فرصة للبيع", text)


class OffersTests(SimpleTestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def test_one_offer_with_the_customers_photos_only(self):
        path = make_zip(self.folder, "+966 55 408 1823.zip", IPHONE_CHAT,
                        ["00000001-PHOTO-ours.jpg", "00000002-PHOTO-before.jpg", "00000003-PHOTO-after.jpg"])
        chat = read_chat(path)
        self.assertEqual(chat.phone, "+966554081823")
        [offer] = find_offers(chat, KNOWN)
        # Ours is an offer we sent them; the one before the details goes with the first offer.
        self.assertEqual(offer.images, ["00000002-PHOTO-before.jpg", "00000003-PHOTO-after.jpg"])
        details = offer.details(KNOWN)
        self.assertEqual(
            (details["property_type"], details["district"], details["area"], details["facade"], details["street_width"],
             details["plan_number"], details["price_display"], details["location_url"]),
            ("أرض", "الخير", 387.5, "جنوبية", 20, "3482", "420,000", "https://maps.app.goo.gl/abc"),
        )

    def test_photos_saved_from_the_windows_app_pair_with_their_message_by_time(self):
        chat = IPHONE_CHAT + (
            "[11/12/26, 10:17:00 PM] +966 55 408 1823: <image omitted>\n"
            "[11/12/26, 10:17:05 PM] You: <image omitted>\n"
        )
        path = make_zip(self.folder, "+966 55 408 1823.zip", chat)
        for name in ("WhatsApp Image 2026-11-12 at 10.17.00 PM.jpeg",  # the customer's
                     "WhatsApp Image 2026-11-12 at 10.17.05 PM.jpeg",  # ours, not theirs
                     "WhatsApp Image 2026-11-12 at 11.30.00 PM.jpeg"):  # from another chat
            (Path(self.folder) / name).write_bytes(jpeg())
        [offer] = find_offers(read_chat(path), KNOWN)
        self.assertEqual(offer.images, ["WhatsApp Image 2026-11-12 at 10.17.00 PM.jpeg"])

    def test_photos_in_a_folder_beside_a_text_only_export(self):
        path = make_zip(self.folder, "+966 55 408 1823.zip", IPHONE_CHAT)
        beside = Path(self.folder) / "+966 55 408 1823"
        beside.mkdir()
        (beside / "land.jpg").write_bytes(jpeg())
        [offer] = find_offers(read_chat(path), KNOWN)
        self.assertEqual(offer.images, ["land.jpg"])


@override_settings(MEDIA_ROOT=tempfile.gettempdir() + "/rehlet-test-media")
class ImportCommandTests(TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        (self.folder / "offers").mkdir()
        (self.folder / "requests").mkdir()
        for name in KNOWN:
            Property.objects.create(title="x", district=name, external_id=f"k-{name}")

    def _run(self, apply=True):
        out = StringIO()
        call_command("import_whatsapp", offers=str(self.folder / "offers"), requests=str(self.folder / "requests"),
                     apply=apply, stdout=out)
        return out.getvalue()

    def test_adds_the_offer_once_and_its_photos_when_they_arrive_later(self):
        make_zip(self.folder / "offers", "+966 55 408 1823.zip", IPHONE_CHAT)
        self.assertNotIn("554081823", self._run(apply=False))  # numbers are masked in the report
        self.assertFalse(Property.objects.filter(is_agency_property=True).exists())
        self._run()
        prop = Property.objects.get(is_agency_property=True)
        self.assertEqual((prop.district, prop.price_value, prop.owner.phone, prop.images.count()), ("الخير", 420000, "+966554081823", 0))
        self.assertNotIn("554081823", prop.description)
        # Exported again with media: no second listing, the photos join the first.
        make_zip(self.folder / "offers", "+966 55 408 1823.zip", IPHONE_CHAT, ["00000002-PHOTO-before.jpg", "00000003-PHOTO-after.jpg"])
        self._run()
        self.assertEqual(Property.objects.filter(is_agency_property=True).count(), 1)
        self.assertEqual(prop.images.count(), 2)

    def test_a_new_customer_request_is_added_and_a_known_one_left_alone(self):
        chat = "[11/12/26, 8:00:00 PM] +966 50 000 0001: ابي شقة للايجار في النرجس او قرطبة بحدود 24 الف\n"
        make_zip(self.folder / "requests", "+966 50 000 0001.zip", chat)
        self._run()
        request = PropertyRequest.objects.get(is_agency_request=True)
        self.assertEqual((request.property_type, request.purpose, request.max_price), ("شقة", "للإيجار", 24000))
        self.assertEqual(set(request.district.split(" - ")), {"النرجس", "قرطبة"})
        self._run()
        self.assertEqual(PropertyRequest.objects.filter(customer__phone="+966500000001").count(), 1)
        self.assertEqual(Customer.objects.filter(phone="+966500000001").count(), 1)


class VideoImportTests(SimpleTestCase):
    def test_saved_videos_pair_with_their_message_and_count_apart_from_photos(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        chat = IPHONE_CHAT + "[11/12/26, 10:17:00 PM] +966 55 408 1823: [Forwarded] <video omitted>\n"
        path = make_zip(folder, "+966 55 408 1823.zip", chat)
        mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32
        (Path(folder) / "WhatsApp Video 2026-11-12 at 10.17.00 PM.mp4").write_bytes(mp4)
        (Path(folder) / "WhatsApp Image 2026-11-12 at 10.17.00 PM.jpeg").write_bytes(jpeg())  # no photo was left out then
        from listings.whatsapp_import import usable_videos
        chat_read = read_chat(path)
        [offer] = find_offers(chat_read, KNOWN)
        self.assertEqual(offer.images, ["WhatsApp Video 2026-11-12 at 10.17.00 PM.mp4"])
        self.assertEqual([name for name, _ in usable_videos(chat_read, offer.images, 5)], offer.images)
