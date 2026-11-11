from datetime import datetime, timezone as dt_timezone

from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from listings.models import Customer, Property, PropertyRequest


def day(n):
    return datetime(2026, 11, n, tzinfo=dt_timezone.utc)


class StaffListSortingTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="sorter", password="pw12345678", is_staff=True))

    def _request(self, name, requested_at=None, external_id=None, max_price=None):
        request = PropertyRequest.objects.create(
            customer=Customer.objects.create(name=name, phone=f"05{PropertyRequest.objects.count():08d}"),
            external_id=external_id, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
            city="الرياض", district="الملقا", max_price=max_price,
        )
        PropertyRequest.objects.filter(id=request.id).update(requested_at=requested_at)
        return request

    def _property(self, title, price, listed_at=None):
        prop = Property.objects.create(
            title=title, city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
            price_display=price, external_id=f"x-{title}",
        )
        Property.objects.filter(id=prop.id).update(listed_at=listed_at)
        return prop

    def _names(self, query):
        return [row["customer"]["name"] for row in self.client.get(f"/api/employee/requests/{query}").data["results"]]

    def test_requests_sort_by_date_either_way(self):
        self._request("old", day(1), "a" * 24)
        self._request("new", day(9), "b" * 24)
        self._request("mid", day(5), "c" * 24)
        self.assertEqual(self._names("?sort=-date"), ["new", "mid", "old"])
        self.assertEqual(self._names("?sort=date"), ["old", "mid", "new"])

    def test_newest_request_comes_first_by_default(self):
        self._request("old", day(1), "a" * 24)
        self._request("new", day(9), "b" * 24)
        self.assertEqual(self._names(""), ["new", "old"])

    def test_undated_synced_rows_sort_by_the_day_they_were_added(self):
        self._request("dated", day(1), "a" * 24)
        self._request("undated", None, "b" * 24)  # Added today, after the 1st.
        self.assertEqual(self._names("?sort=-date"), ["undated", "dated"])

    def test_empty_values_go_last_both_ways(self):
        self._request("cheap", max_price=100)
        self._request("no budget")
        self._request("dear", max_price=900)
        self.assertEqual(self._names("?sort=price"), ["cheap", "dear", "no budget"])
        self.assertEqual(self._names("?sort=-price"), ["dear", "cheap", "no budget"])

    def test_unknown_sort_falls_back_to_the_default(self):
        self._request("old", day(1), "a" * 24)
        self._request("new", day(9), "b" * 24)
        self.assertEqual(self._names("?sort=customer__phone"), ["new", "old"])
        self.assertEqual(self.client.get("/api/employee/requests/?sort=-").status_code, 200)

    def test_properties_sort_by_price_and_offer_date(self):
        self._property("mid", "500,000", day(3))
        self._property("cheap", "100,000", day(9))
        self._property("dear", "900,000", day(1))
        titles = lambda q: [row["title"] for row in self.client.get(f"/api/employee/properties/{q}").data["results"]]
        self.assertEqual(titles("?sort=price"), ["cheap", "mid", "dear"])
        self.assertEqual(titles("?sort=-date"), ["cheap", "mid", "dear"])
        self.assertEqual(titles(""), ["dear", "cheap", "mid"])  # Newest added first, as before.

    def test_lists_say_how_many_pages_and_take_a_page_size(self):
        for i in range(5):
            self._request(f"c{i}")
        data = self.client.get("/api/employee/requests/?page_size=2&page=3").data
        self.assertEqual((data["count"], data["total_pages"], data["page_size"], len(data["results"])), (5, 3, 2, 1))
        capped = self.client.get("/api/employee/requests/?page_size=5000").data
        self.assertEqual(capped["page_size"], 100)

    def test_match_list_pages_carry_the_page_count(self):
        data = self.client.get("/api/employee/matches/?sort=-date").data
        self.assertEqual((data["count"], data["total_pages"], data["page_size"]), (0, 1, 25))
