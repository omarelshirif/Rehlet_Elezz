import io
import os
import shutil
import tempfile
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import SimpleTestCase, TestCase, override_settings
from PIL import Image, ImageDraw
from rest_framework.test import APIClient, APITestCase

from listings import clipboard, image_cleaning, image_reader, sync_runner
from listings.image_cleaning import (
    AQAR_BAR, cleaned_copy, frame_of, is_advertiser_text, plan_for, ready_to_share,
)
from listings.image_reader import ReaderUnavailable
from listings.management.commands.clean_images import waiting_photo_ids
from listings.models import Customer, Property, PropertyImage, PropertyMatch, PropertyRequest

MEDIA = tempfile.mkdtemp()
WIDTH, HEIGHT = 400, 600
PHONE_BANNER = {"text": "للتواصل 0501234567", "box": (40, 560, 360, 585)}


def line(text, left, top, right, bottom):
    return {"text": text, "box": (left, top, right, bottom)}


def photo_bytes(size=(WIDTH, HEIGHT), colour=(200, 180, 160)):
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, "JPEG")
    return buffer.getvalue()


class AdvertiserTextTests(SimpleTestCase):
    def test_a_phone_number_in_any_spelling_is_caught(self):
        for text in ("0501234567", "050 123 45 67", "٠٥٠١٢٣٤٥٦٧", "966501234567 واتساب", "9200 12345"):
            self.assertTrue(is_advertiser_text(text), text)

    def test_a_licence_an_address_or_an_office_name_is_caught(self):
        for text in (
            "رخصة فال: 1200020225", "info@office.sa", "www.office.com", "office.com.sa", "@TheOffice",
            "مكتب طارق للعقارات", "شركة الريادة العقارية", "Najm Oraid Real Estate",
        ):
            self.assertTrue(is_advertiser_text(text), text)

    def test_what_describes_the_listing_is_left(self):
        for text in (
            "غرفة نوم ٤", "4 أدوار مكتبية وقبو مواقف", "المساحة 600 م2", "السعر 1,250,000 ريال",
            "عقار AQAR", "wasalf.com 9", "sa.aqar.fm", "mapservice.alriyadh.gov.sa", "N.2700124.42 E.679822.14", "24.713552, 46.675297", "1111111111", "Bathroom 3",
            "7039576281800000",  # a land parcel's id on a plan
        ):
            self.assertFalse(is_advertiser_text(text), text)


class PlanTests(SimpleTestCase):
    def test_a_photo_with_only_the_site_watermark_is_left(self):
        plan = plan_for([line("عقار", 180, 280, 230, 300), line("AQAR", 180, 300, 230, 310)], WIDTH, HEIGHT)
        self.assertEqual((plan.status, plan.box, plan.blurs), ("clean", (0, 0, WIDTH, HEIGHT), []))

    def test_a_banner_at_the_bottom_is_cut_off_with_its_other_line(self):
        lines = [line("0501234567", 40, 560, 200, 585), line("روفا", 250, 548, 360, 580)]
        plan = plan_for(lines, WIDTH, HEIGHT)
        self.assertEqual(plan.status, "cleaned")
        self.assertEqual(plan.box[:3], (0, 0, WIDTH))
        self.assertLess(plan.box[3], 548)
        self.assertEqual(plan.blurs, [])

    def test_a_banner_at_the_top_and_one_at_the_bottom_both_go(self):
        lines = [line("مكتب النجاح للعقارات", 60, 20, 340, 50), line("0501234567", 40, 560, 200, 585)]
        plan = plan_for(lines, WIDTH, HEIGHT)
        self.assertEqual(plan.status, "cleaned")
        self.assertGreater(plan.box[1], 50)
        self.assertLess(plan.box[3], 560)

    def test_a_sign_in_the_middle_is_blurred_with_the_lines_touching_it(self):
        lines = [
            line("نجم عريض", 100, 250, 300, 280), line("0502308535", 100, 285, 190, 300),
            line("غرفة", 20, 20, 60, 35),
        ]
        plan = plan_for(lines, WIDTH, HEIGHT)
        self.assertEqual((plan.status, plan.box), ("cleaned", (0, 0, WIDTH, HEIGHT)))
        self.assertCountEqual(plan.blurs, [(100, 285, 190, 300), (100, 250, 300, 280)])

    def test_the_rest_of_a_caught_line_beside_it_is_blurred_too(self):
        lines = [line("للعقارات", 180, 290, 250, 315), line("العامودي", 262, 292, 340, 316)]
        self.assertCountEqual(plan_for(lines, WIDTH, HEIGHT).blurs, [(180, 290, 250, 315), (262, 292, 340, 316)])

    def test_the_same_line_read_by_both_languages_counts_once(self):
        lines = [line("0502308535", 100, 285, 190, 300), line("0502308535", 101, 286, 191, 300)]
        self.assertEqual(plan_for(lines, WIDTH, HEIGHT).blurs, [(100, 285, 191, 300)])

    def test_a_picture_covered_in_writing_is_an_advert(self):
        lines = [line(f"شقة للإيجار سطر {n}", 40, 30 + n * 45, 360, 60 + n * 45) for n in range(10)]
        lines.append(line("0501234567", 40, 560, 200, 585))
        self.assertEqual(plan_for(lines, WIDTH, HEIGHT).status, "ad")

    def test_a_picture_that_would_lose_half_its_height_is_an_advert(self):
        lines = [line("0501234567", 40, 140, 200, 148), line("0551234567", 40, 455, 200, 463)]
        self.assertEqual(plan_for(lines, WIDTH, HEIGHT).status, "ad")

    def test_a_logo_bar_goes_even_with_nothing_written(self):
        plan = plan_for([], WIDTH, HEIGHT, frame=(0, 0, 360, HEIGHT), logo_bar=True)
        self.assertEqual((plan.status, plan.box), ("cleaned", (0, 0, 360, HEIGHT)))

    def test_padding_with_no_logo_is_left_alone(self):
        plan = plan_for([], WIDTH, HEIGHT, frame=(0, 80, WIDTH, 520), logo_bar=False)
        self.assertEqual((plan.status, plan.box), ("clean", (0, 0, WIDTH, HEIGHT)))

    def test_the_bands_are_measured_inside_the_padding(self):
        # A phone screenshot: black above and below, the number near the bottom of the photo itself.
        plan = plan_for([line("0501234567", 40, 480, 200, 500)], WIDTH, HEIGHT, frame=(0, 80, WIDTH, 520))
        self.assertEqual(plan.status, "cleaned")
        self.assertEqual(plan.box[1], 80)
        self.assertLess(plan.box[3], 480)


class PictureTests(SimpleTestCase):
    def test_the_grey_bar_with_a_logo_on_it_is_found(self):
        picture = Image.new("RGB", (WIDTH, HEIGHT), (200, 180, 160))
        draw = ImageDraw.Draw(picture)
        draw.rectangle((340, 0, WIDTH, HEIGHT), fill=AQAR_BAR)
        draw.rectangle((350, 10, 390, 50), fill=(255, 255, 255))  # the logo
        box, logo_bar = frame_of(picture)
        self.assertTrue(logo_bar)
        self.assertEqual((box[0], box[1], box[3]), (0, 0, HEIGHT))
        self.assertTrue(330 <= box[2] <= 340, box)

    def test_black_padding_is_found_but_is_not_a_logo_bar(self):
        picture = Image.new("RGB", (WIDTH, HEIGHT), (200, 180, 160))
        draw = ImageDraw.Draw(picture)
        draw.rectangle((0, 0, WIDTH, 80), fill=(0, 0, 0))
        draw.rectangle((0, 520, WIDTH, HEIGHT), fill=(0, 0, 0))
        box, logo_bar = frame_of(picture)
        self.assertFalse(logo_bar)
        self.assertTrue(80 <= box[1] <= 92 and 508 <= box[3] <= 520, box)

    def test_a_plain_photo_has_no_bars(self):
        self.assertEqual(frame_of(Image.new("RGB", (WIDTH, HEIGHT), (200, 180, 160))), ((0, 0, WIDTH, HEIGHT), False))

    def test_the_copy_is_cut_and_blurred_and_the_picture_given_is_untouched(self):
        picture = Image.new("RGB", (WIDTH, HEIGHT), (200, 180, 160))
        ImageDraw.Draw(picture).rectangle((100, 250, 300, 300), fill=(0, 0, 0))
        before = picture.tobytes()
        plan = image_cleaning.Plan(status="cleaned", box=(0, 0, WIDTH, 500), blurs=[(100, 250, 300, 300)])
        copy = cleaned_copy(picture, plan)
        self.assertEqual(copy.size, (WIDTH, 500))
        self.assertNotEqual(copy.getpixel((200, 275)), (0, 0, 0))
        self.assertEqual(copy.getpixel((20, 20)), (200, 180, 160))
        self.assertEqual(picture.tobytes(), before)

    def test_the_blur_reaches_the_line_under_the_one_that_was_read(self):
        # The reader caught the office's name on a sign and missed the number under it.
        picture = Image.new("RGB", (WIDTH, HEIGHT), (200, 180, 160))
        ImageDraw.Draw(picture).rectangle((120, 305, 280, 325), fill=(0, 0, 0))
        plan = image_cleaning.Plan(status="cleaned", box=(0, 0, WIDTH, HEIGHT), blurs=[(100, 270, 300, 300)])
        self.assertNotEqual(cleaned_copy(picture, plan).getpixel((200, 315)), (0, 0, 0))

    def test_a_logo_card_is_told_from_a_photo(self):
        card = Image.new("RGB", (WIDTH, HEIGHT), (134, 92, 60))
        ImageDraw.Draw(card).rectangle((150, 250, 250, 330), fill=(255, 255, 255))
        self.assertTrue(image_cleaning.is_flat_graphic(card))
        photo = Image.linear_gradient("L").resize((WIDTH, HEIGHT)).convert("RGB")
        self.assertFalse(image_cleaning.is_flat_graphic(photo))


@override_settings(MEDIA_ROOT=MEDIA)
class StoredPhotoTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.prop = Property.objects.create(title="فيلا", external_id="x1", city="الرياض", is_active=True)

    def photo(self, prop=None, name="villa.jpg", data=None):
        image = PropertyImage(property=prop or self.prop)
        image.image.save(name, ContentFile(data or photo_bytes()), save=True)
        return image

    def check(self, images, *readings):
        with mock.patch.object(image_cleaning, "read_photos", return_value=list(readings)) as read:
            image_cleaning.check_images(images)
        return read


class CheckImagesTests(StoredPhotoTestCase):
    def test_a_cleaned_copy_is_saved_beside_the_original_which_stays_as_it_was(self):
        image = self.photo()
        original = open(image.image.path, "rb").read()
        self.check([image], [PHONE_BANNER])
        image.refresh_from_db()
        self.assertEqual(image.clean_status, PropertyImage.CLEANED)
        self.assertEqual(open(image.image.path, "rb").read(), original)
        self.assertIn("properties/cleaned/", image.cleaned_image.name)
        with Image.open(image.cleaned_image.path) as copy:
            self.assertEqual(copy.width, WIDTH)
            self.assertLess(copy.height, 560)
        self.assertTrue(image.get_url().endswith(image.cleaned_image.name))

    def test_each_outcome_is_recorded_and_only_a_cleaned_photo_gets_a_copy(self):
        plain, advert, broken = self.photo(), self.photo(), self.photo()
        poster = [line(f"شقة للإيجار سطر {n}", 40, 30 + n * 45, 360, 60 + n * 45) for n in range(10)]
        self.check([plain, advert, broken], [line("غرفة نوم", 20, 20, 90, 40)], [*poster, PHONE_BANNER], None)
        for image, status in ((plain, PropertyImage.CLEAN), (advert, PropertyImage.ADVERT), (broken, PropertyImage.UNREADABLE)):
            image.refresh_from_db()
            self.assertEqual(image.clean_status, status)
            self.assertFalse(image.cleaned_image)
            self.assertTrue(image.get_url().endswith(image.image.name))

    def test_a_logo_card_with_the_offices_name_on_it_is_hidden_not_blurred(self):
        image = self.photo(data=photo_bytes(colour=(134, 92, 60)))
        self.check([image], [line("عصر الخير للخدمات العقارية", 100, 290, 300, 315)])
        image.refresh_from_db()
        self.assertEqual(image.clean_status, PropertyImage.ADVERT)
        self.assertFalse(image.cleaned_image)

    def test_a_file_that_is_not_a_picture_is_recorded_as_unreadable(self):
        image = self.photo(data=b"not a picture")
        self.check([image], [PHONE_BANNER])
        self.assertEqual(PropertyImage.objects.get(pk=image.pk).clean_status, PropertyImage.UNREADABLE)

    @override_settings(AGENCY_NAME="تركي الحربي للتسويق العقاري")
    def test_our_own_name_on_a_photo_is_not_an_advertisers(self):
        image = self.photo()
        self.check([image], [line("تركي الحربي للتسويق العقاري", 40, 560, 360, 585)])
        self.assertEqual(PropertyImage.objects.get(pk=image.pk).clean_status, PropertyImage.CLEAN)

    def test_nothing_is_recorded_when_the_reader_cannot_run(self):
        image = self.photo()
        with mock.patch.object(image_cleaning, "read_photos", side_effect=ReaderUnavailable("x")):
            with self.assertRaises(ReaderUnavailable):
                image_cleaning.check_images([image])
        self.assertEqual(PropertyImage.objects.get(pk=image.pk).clean_status, PropertyImage.UNCHECKED)

    def test_no_copy_is_left_behind_when_the_outcome_cannot_be_recorded(self):
        image = self.photo()
        folder = os.path.join(MEDIA, "properties", "cleaned")
        os.makedirs(folder, exist_ok=True)
        before = set(os.listdir(folder))
        with mock.patch.object(PropertyImage.objects, "bulk_update", side_effect=OperationalError("database is locked")):
            with self.assertRaises(OperationalError):
                self.check([image], [PHONE_BANNER])
        self.assertEqual(set(os.listdir(folder)), before)
        self.assertEqual(PropertyImage.objects.get(pk=image.pk).clean_status, PropertyImage.UNCHECKED)

    def test_deleting_the_photo_deletes_its_cleaned_copy_too(self):
        image = self.photo()
        self.check([image], [PHONE_BANNER])
        original, copy = image.image.path, image.cleaned_image.path
        image.delete()
        self.assertFalse(os.path.exists(original) or os.path.exists(copy))


POSTER = [*(line(f"شقة للإيجار سطر {n}", 40, 30 + n * 45, 360, 60 + n * 45) for n in range(10)), PHONE_BANNER]


class AdvertOnlyListingTests(StoredPhotoTestCase):
    """A listing left with no photo to show is off the site and its matches are hidden, unless it is ours."""

    def setUp(self):
        super().setUp()
        customer = Customer.objects.create(name="Buyer", phone="+966500000072")
        self.request_obj = PropertyRequest.objects.create(customer=customer, purpose="للبيع", city="الرياض", request_type="شراء")
        PropertyMatch.objects.create(request=self.request_obj, property=self.prop, match_score=90)
        self.poster = self.photo()

    def shown(self, source="customers"):
        self.request_obj.refresh_from_db()
        self.prop.refresh_from_db()
        on_site = self.client.get(f"/api/properties/?source={source}").data["count"]
        return self.prop.advert_image_count, on_site, self.request_obj.visible_matches

    def test_it_shows_until_its_only_photo_is_found_to_be_an_advert(self):
        self.assertEqual(self.shown(), (0, 1, 1))
        self.check([self.poster], POSTER)
        self.assertEqual(self.shown(), (1, 0, 0))

    def test_a_photo_to_show_brings_it_back_and_losing_that_photo_hides_it_again(self):
        self.check([self.poster], POSTER)
        real = self.photo(name="room.jpg")
        self.assertEqual(self.shown(), (1, 1, 1))
        real.delete()
        self.assertEqual(self.shown(), (1, 0, 0))

    def test_an_employee_showing_the_photo_brings_it_back(self):
        self.check([self.poster], POSTER)
        staff = APIClient()
        staff.force_authenticate(User.objects.create_user(username="s3", password="pw12345678", is_staff=True))
        url = f"/api/employee/properties/{self.prop.id}/images/{self.poster.id}/"
        self.assertEqual(staff.patch(url, {"use_original": True}, format="json").status_code, 200)
        self.assertEqual(self.shown(), (0, 1, 1))

    def test_deleting_the_advert_leaves_a_listing_without_photos(self):
        self.check([self.poster], POSTER)
        self.poster.delete()
        self.prop.refresh_from_db()
        self.assertEqual((self.prop.image_count, self.prop.advert_image_count), (0, 0))
        self.assertEqual(self.shown(), (0, 0, 0))

    def test_our_own_listing_stays_up_with_only_an_advert(self):
        Property.objects.filter(pk=self.prop.pk).update(is_agency_property=True)
        self.check([self.poster], POSTER)
        self.assertEqual(self.shown("agency"), (1, 1, 1))

    def test_land_stays_up_as_it_does_without_photos(self):
        Property.objects.filter(pk=self.prop.pk).update(property_type="أرض سكنية")
        self.check([self.poster], POSTER)
        self.assertEqual(self.shown(), (1, 1, 1))


class SharingTests(StoredPhotoTestCase):
    def test_an_unchecked_photo_is_checked_before_it_goes_and_an_advert_does_not_go(self):
        checked = self.photo()
        PropertyImage.objects.filter(pk=checked.pk).update(clean_status=PropertyImage.CLEAN)
        checked.refresh_from_db()
        fresh, poster = self.photo(), self.photo()
        advert = [line(f"شقة للإيجار سطر {n}", 40, 30 + n * 45, 360, 60 + n * 45) for n in range(10)]
        with mock.patch.object(image_cleaning, "read_photos", return_value=[[PHONE_BANNER], [*advert, PHONE_BANNER]]) as read:
            ready = ready_to_share([checked, fresh, poster])
        self.assertEqual(ready, [checked, fresh])
        self.assertEqual(len(read.call_args.args[0]), 2)  # the checked one is not read again
        self.assertEqual(fresh.clean_status, PropertyImage.CLEANED)

    def test_photos_still_go_when_the_reader_cannot_run(self):
        image = self.photo()
        with mock.patch.object(image_cleaning, "read_photos", side_effect=ReaderUnavailable("x")):
            self.assertEqual(ready_to_share([image]), [image])

    @override_settings(IMAGE_CLEANING_ENABLED=False)
    def test_nothing_is_read_when_cleaning_is_switched_off(self):
        image = self.photo()
        with mock.patch.object(image_cleaning, "read_photos") as read:
            self.assertEqual(ready_to_share([image]), [image])
        read.assert_not_called()

    def test_the_file_copied_for_whatsapp_is_the_cleaned_one(self):
        image = self.photo()
        self.check([image], [PHONE_BANNER])
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        done = mock.Mock(returncode=0)
        with mock.patch.object(clipboard, "FOLDER", folder), mock.patch.object(clipboard.sys, "platform", "win32"), \
                mock.patch.object(clipboard.subprocess, "run", return_value=done):
            self.assertEqual(clipboard.copy_photos([image]), 1)
        with Image.open(os.path.join(folder, "photo-1.jpg")) as copied:
            self.assertLess(copied.height, 560)


class ReaderTests(SimpleTestCase):
    def test_it_says_so_anywhere_but_windows(self):
        with mock.patch.object(image_reader.sys, "platform", "linux"):
            with self.assertRaises(ReaderUnavailable):
                image_reader.read_photos(["a.jpg"])

    def test_the_readings_come_back_in_the_order_given_however_many_readers_ran(self):
        paths = [f"p{n}.jpg" for n in range(450)]
        with mock.patch.object(image_reader.sys, "platform", "win32"), \
                mock.patch.object(image_reader, "_read_batch", side_effect=lambda batch: [[{"text": path}] for path in batch]) as batch:
            read = image_reader.read_photos(paths, workers=4)
        self.assertEqual([lines[0]["text"] for lines in read], paths)
        self.assertEqual(batch.call_count, 4)

    def test_a_single_line_and_no_lines_both_read_as_a_list(self):
        one = image_reader._lines({"lines": {"text": "0501234567", "box": [1, 2, 3, 4]}})
        self.assertEqual(one, [{"text": "0501234567", "box": (1, 2, 3, 4)}])
        self.assertEqual(image_reader._lines({"lines": []}), [])


@override_settings(MEDIA_ROOT=MEDIA)
class ShownPhotosApiTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username="s1", password="pw12345678", is_staff=True)
        self.prop = Property.objects.create(title="فيلا", external_id="x1", city="الرياض", is_active=True, image_count=3)
        self.advert = self.prop.images.create(image="properties/images/a.jpg", clean_status=PropertyImage.ADVERT)
        self.cleaned = self.prop.images.create(
            image="properties/images/b.jpg", cleaned_image="properties/cleaned/b-clean.jpg",
            clean_status=PropertyImage.CLEANED,
        )
        self.plain = self.prop.images.create(image="properties/images/c.jpg")

    def test_visitors_get_the_cleaned_copy_and_no_adverts(self):
        detail = self.client.get(f"/api/properties/{self.prop.id}/").data
        self.assertEqual([image["id"] for image in detail["images"]], [self.cleaned.id, self.plain.id])
        self.assertTrue(detail["images"][0]["url"].endswith("properties/cleaned/b-clean.jpg"))
        [listed] = self.client.get("/api/properties/?source=customers").data["results"]
        self.assertTrue(listed["main_image"].endswith("properties/cleaned/b-clean.jpg"))

    def test_a_match_shows_the_same_photos(self):
        self.client.force_authenticate(self.staff)
        customer = Customer.objects.create(name="Buyer", phone="+966500000071")
        request = PropertyRequest.objects.create(customer=customer, purpose="للبيع", city="الرياض", request_type="شراء")
        PropertyMatch.objects.create(request=request, property=self.prop, match_score=90)
        [match] = self.client.get(f"/api/employee/requests/{request.id}/matches/").data["matches"]
        self.assertEqual([image["id"] for image in match["property_images"]], [self.cleaned.id, self.plain.id])

    def test_the_employees_editor_lists_every_photo_with_what_was_done_to_it(self):
        self.client.force_authenticate(self.staff)
        detail = self.client.get(f"/api/employee/properties/{self.prop.id}/").data
        self.assertEqual([image["id"] for image in detail["images"]], [self.cleaned.id, self.plain.id])
        self.assertEqual(
            [(image["id"], image["clean_status"]) for image in detail["editable_images"]],
            [(self.advert.id, "ad"), (self.cleaned.id, "cleaned"), (self.plain.id, "")],
        )
        self.assertTrue(detail["editable_images"][1]["original_url"].endswith("properties/images/b.jpg"))

    def test_an_employee_can_go_back_to_the_original(self):
        self.client.force_authenticate(self.staff)
        for image in (self.cleaned, self.advert):
            res = self.client.patch(
                f"/api/employee/properties/{self.prop.id}/images/{image.id}/", {"use_original": True}, format="json",
            )
            self.assertEqual((res.status_code, res.data["clean_status"]), (200, "kept"))
            self.assertEqual(res.data["url"], res.data["original_url"])
        detail = self.client.get(f"/api/properties/{self.prop.id}/").data
        self.assertEqual(len(detail["images"]), 3)
        self.assertFalse(PropertyImage.objects.get(pk=self.cleaned.pk).cleaned_image)

    def test_going_back_is_for_staff_and_needs_to_be_asked_for(self):
        url = f"/api/employee/properties/{self.prop.id}/images/{self.cleaned.id}/"
        self.assertIn(self.client.patch(url, {"use_original": True}, format="json").status_code, (401, 403))
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.patch(url, {}, format="json").status_code, 400)
        self.assertEqual(PropertyImage.objects.get(pk=self.cleaned.pk).clean_status, PropertyImage.CLEANED)


@override_settings(IMAGE_CLEANING_PER_HOUR=50)
class CleanImagesCommandTests(StoredPhotoTestCase):
    def run_command(self, readings=None, **options):
        out = StringIO()
        read = mock.patch.object(image_cleaning, "read_photos", side_effect=readings or (lambda paths, workers: [[] for _ in paths]))
        with read as reader:
            call_command("clean_images", stdout=out, **options)
        return out.getvalue(), reader

    def test_our_listings_come_first_then_matched_ones_then_the_rest(self):
        ours = Property.objects.create(title="لنا", city="الرياض", is_agency_property=True, is_active=True)
        matched = Property.objects.create(title="متوافق", external_id="x2", city="الرياض", is_active=True)
        ended = Property.objects.create(title="منتهي", external_id="x3", city="الرياض", is_active=False)
        customer = Customer.objects.create(name="Buyer", phone="+966500000072")
        request = PropertyRequest.objects.create(customer=customer, purpose="للبيع", city="الرياض", request_type="شراء")
        photos = {name: self.photo(prop) for name, prop in (("ended", ended), ("other", self.prop), ("matched", matched), ("ours", ours))}
        PropertyMatch.objects.create(request=request, property=matched, match_score=90)
        self.assertEqual(
            waiting_photo_ids(10), [photos[name].id for name in ("ours", "matched", "other", "ended")],
        )
        self.assertEqual(waiting_photo_ids(2), [photos["ours"].id, photos["matched"].id])

    def test_it_checks_up_to_its_limit_and_says_what_is_left(self):
        photos = [self.photo() for _ in range(3)]
        output, _ = self.run_command(limit=2)
        self.assertIn("فحص الصور: فُحص 2", output)
        self.assertIn("الباقي 1", output)
        statuses = sorted(PropertyImage.objects.filter(pk__in=[p.pk for p in photos]).values_list("clean_status", flat=True))
        self.assertEqual(statuses, ["", "clean", "clean"])

    def test_a_checked_photo_is_not_checked_again(self):
        self.photo()
        self.run_command()
        _, reader = self.run_command()
        reader.assert_not_called()

    def test_a_busy_database_puts_the_photos_off_to_the_next_run(self):
        image = self.photo()
        with mock.patch.object(PropertyImage.objects, "bulk_update", side_effect=OperationalError("database is locked")):
            output, _ = self.run_command()
        self.assertIn("تأجل لانشغال قاعدة البيانات 1", output)
        self.assertEqual(PropertyImage.objects.get(pk=image.pk).clean_status, PropertyImage.UNCHECKED)

    def test_it_fails_loudly_when_the_reader_cannot_run(self):
        self.photo()
        with self.assertRaises(CommandError):
            self.run_command(readings=ReaderUnavailable("x"))

    @override_settings(IMAGE_CLEANING_ENABLED=False)
    def test_it_does_nothing_when_switched_off(self):
        self.photo()
        output, reader = self.run_command()
        reader.assert_not_called()
        self.assertIn("متوقف", output)

    @override_settings(IMAGE_CLEANING_PER_HOUR=0)
    def test_the_hourly_cycle_checks_nothing_until_it_is_given_a_number(self):
        image = self.photo()
        output, reader = self.run_command()
        reader.assert_not_called()
        self.assertIn("متوقف", output)
        self.run_command(limit=5)
        self.assertEqual(PropertyImage.objects.get(pk=image.pk).clean_status, PropertyImage.CLEAN)

    def test_it_runs_with_the_hourly_cycle(self):
        self.assertEqual(sync_runner.ALL_COMMANDS["clean_images"], "clean_images")
        self.assertNotIn("clean_images", sync_runner.TASK_COMMANDS)
