"""The request forms choose from what our own listings have."""
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APITestCase

from listings.models import Property


class RequestFormOptionsTests(APITestCase):
    URL = "/api/employee/request-options/"

    def setUp(self):
        cache.clear()
        self.client.force_authenticate(User.objects.create_user("emp", password="pw12345678", is_staff=True))
        common = dict(city="الرياض", purpose="للبيع", image_count=1)
        Property.objects.create(title="a", external_id="o1", property_type="شقة", district="الملقا", **common)
        Property.objects.create(title="typo", external_id="o5", property_type="شقة", district="شارع 174 حي الملقا", **common)
        Property.objects.create(title="b", external_id="o2", property_type="شقة", district="النرجس", **common)
        Property.objects.create(title="b3", external_id="o7", property_type="شقة", district="حي النرجس", **common)
        Property.objects.create(title="b4", external_id="o8", property_type="شقة", district="احد", **common)
        Property.objects.create(title="b5", external_id="o9", property_type="شقة", district="أحد", **common)
        Property.objects.create(title="b6", external_id="o10", property_type="شقة", district="أحد", **common)
        Property.objects.create(title="b2", external_id="o6", property_type="شقة", district="النرجس", **common)
        Property.objects.create(title="c", external_id="o3", property_type="عمارة", district="الملقا", **common)
        Property.objects.create(
            title="ended", external_id="o4", property_type="مزرعة", district="العليا", is_active=False, **common,
        )

        self.enterContext(mock.patch("listings.api.match_filters.MIN_LISTINGS_PER_DISTRICT", 2))

    def tearDown(self):
        cache.clear()

    def test_the_menus_list_what_active_listings_have_most_common_first(self):
        data = self.client.get(self.URL).data
        self.assertEqual(data["property_types"], ["شقة", "عمارة"])
        # A district only one listing names is a street address or a misspelling.
        # And one written two ways is listed once, the way most listings write it.
        self.assertEqual(data["districts"], {"الرياض": ["أحد", "الملقا", "النرجس"]})
        self.assertEqual(data["cities"], [{"name": "الرياض", "region": "منطقة الرياض"}])
        self.assertEqual(data["regions"], ["منطقة الرياض"])

    def test_the_public_form_gets_the_same_menus_without_signing_in(self):
        self.client.force_authenticate(None)
        data = self.client.get("/api/property-requests/options/").data
        self.assertEqual(data["property_types"], ["شقة", "عمارة"])
        self.assertEqual(data["districts"], {"الرياض": ["أحد", "الملقا", "النرجس"]})

    def test_only_staff_may_read_them(self):
        self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
        self.assertEqual(self.client.get(self.URL).status_code, 403)
