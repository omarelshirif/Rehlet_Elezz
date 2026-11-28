from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APITestCase

from listings.models import Customer, Property, PropertyRequest


class DashboardNumbersTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="d1", password="pw12345678", is_staff=True))

    def _stats(self):
        return self.client.get("/api/employee/dashboard/").data

    def test_listings_are_counted_by_where_an_employee_finds_them(self):
        for number, (kind, active, agency) in enumerate([
            (Property.AD, True, False), (Property.AD, True, False), (Property.AD, False, False),
            (Property.OWNER, True, False), (Property.BROKER, True, False), (Property.AD, True, True),
        ]):
            Property.objects.create(
                title="t", external_id=str(number), city="الرياض",
                listing_kind=kind, is_active=active, is_agency_property=agency,
            )
        stats = self._stats()
        self.assertEqual(stats["listings_by_kind"], {"ad": 2, "owner": 1, "broker": 1})
        self.assertEqual(stats["customer_properties_count"], 4)
        # Ours: the one on the staff's own tab, which the site doesn't show while it has no photo.
        self.assertEqual((stats["agency_listings_count"], stats["agency_properties_count"]), (1, 0))

    def test_an_empty_platform_reports_zeros_for_every_kind(self):
        self.assertEqual(self._stats()["listings_by_kind"], {"ad": 0, "owner": 0, "broker": 0})

    def test_serious_requests_and_reachable_customers_are_counted(self):
        with_phone = Customer.objects.create(name="A", phone="0500000001")
        without = Customer.objects.create(name="B", external_id="x" * 24)
        fields = dict(purpose="للبيع", property_type="شقة", city="الرياض", district="الملقا")
        PropertyRequest.objects.create(customer=with_phone, is_serious=True, **fields)
        PropertyRequest.objects.create(customer=without, is_serious=True, is_active=False, **fields)
        PropertyRequest.objects.create(customer=without, **fields)
        stats = self._stats()
        self.assertEqual((stats["total_requests_count"], stats["serious_requests_count"]), (2, 1))
        self.assertEqual((stats["total_customers_count"], stats["customers_with_phone_count"]), (2, 1))

    def test_numbers_pulled_in_the_last_day_are_set_against_the_limit(self):
        Customer.objects.create(name="A", phone="0500000001", phone_pulled_at=timezone.now() - timedelta(hours=2))
        Customer.objects.create(name="B", phone="0500000002", phone_pulled_at=timezone.now() - timedelta(hours=30))
        with self.settings(DEALAPP_PHONE_DAILY_LIMIT=80):
            self.assertEqual(self._stats()["phone_pulls"], {"used": 1, "limit": 80})
