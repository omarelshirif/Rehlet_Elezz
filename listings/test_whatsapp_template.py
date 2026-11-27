from urllib.parse import unquote

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from listings.models import Customer, Property, PropertyImage, PropertyMatch, PropertyRequest


class WhatsappTemplateTests(APITestCase):
    def _message(self, customer_name="سعد", **fields):
        customer = Customer.objects.create(name=customer_name, phone=f"05123456{Customer.objects.count():02d}")
        request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", city="الرياض", district="الملقا",
        )
        listing = dict(
            title="عنوان الإعلان", external_id=str(Property.objects.count()), city="الرياض",
            purpose="للبيع", property_type="شقة", district="الملقا",
        )
        listing.update(fields)
        Property.objects.create(**listing)
        return unquote(PropertyMatch.objects.get(request=request_obj).generate_whatsapp_link())

    def test_only_the_name_and_the_listing_change_between_customers(self):
        first = self._message(customer_name="سعد", price_display="400,000", area="120.50", rooms=3, bathrooms=2)
        self.assertIn("📍 الموقع: الملقا - الرياض", first)
        self.assertIn("📏 المساحة: 120.5 م²", first)
        self.assertIn("🛏️ الغرف: 3", first)
        self.assertIn("🚿 دورات المياه: 2", first)
        self.assertIn("💰 السعر: 400,000 ر.س", first)
        PropertyMatch.objects.all().delete()
        Property.objects.all().delete()
        second = self._message(customer_name="منى", price_display="400,000", area="120.50", rooms=3, bathrooms=2)
        self.assertEqual(first.split("text=")[1].replace("سعد", "منى"), second.split("text=")[1])

    def test_unknown_details_are_left_out(self):
        message = self._message()
        self.assertNotIn("المساحة", message)
        self.assertNotIn("الغرف", message)
        self.assertIn("💰 السعر: عند التواصل", message)

    def test_large_area_is_readable(self):
        self.assertIn("1,250,000 م²", self._message(area="1250000.00"))

    def test_nothing_from_the_source_goes_to_the_customer(self):
        message = self._message(
            description="اتصل على 0551112222", advertiser_name="شركة المعلن",
            agent_name="مسؤول الإعلان", agent_phone="+966551112222", link="https://sa.aqar.fm/x",
        )
        for private in ("0551112222", "شركة المعلن", "مسؤول الإعلان", "551112222", "aqar.fm"):
            self.assertNotIn(private, message)


class MatchImagesTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        customer = Customer.objects.create(name="سعد", phone="0512345678")
        self.request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", city="الرياض", district="الملقا",
        )
        self.listing = Property.objects.create(
            title="t", external_id="1", city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
        )
        self.url = f"/api/employee/requests/{self.request_obj.id}/matches/"
        # Matches to a listing without photos are hidden unless asked for.
        self.all_url = f"{self.url}?show=all"

    def _add_image(self, name):
        return PropertyImage.objects.create(property=self.listing, image=SimpleUploadedFile(name, b"x"))

    def test_every_image_of_the_listing_comes_with_the_match(self):
        images = [self._add_image("qa_a.jpg"), self._add_image("qa_b.jpg")]
        self.addCleanup(lambda: [image.image.delete(save=False) for image in images])
        rows = self.client.get(self.url).data["matches"][0]["property_images"]
        self.assertEqual([row["id"] for row in rows], [image.id for image in images])
        self.assertTrue(all(row["url"] for row in rows))

    def test_a_listing_with_no_images_gives_an_empty_list(self):
        self.assertEqual(self.client.get(self.all_url).data["matches"][0]["property_images"], [])

    def test_images_do_not_add_a_query_per_match(self):
        with CaptureQueriesContext(connection) as one:
            self.client.get(self.all_url)
        for index in range(2, 6):
            Property.objects.create(
                title="t", external_id=str(index), city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
            )
        self.assertEqual(PropertyMatch.objects.filter(request=self.request_obj).count(), 5)
        with CaptureQueriesContext(connection) as many:
            self.client.get(self.all_url)
        self.assertEqual(len(one), len(many))
