from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from listings.matcher import refresh_latest_match
from listings.models import Customer, Property, PropertyMatch, PropertyRequest


class MatchListPaginationTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s11", password="pw12345678", is_staff=True))
        self.prop = Property.objects.create(
            title="t", external_id="p1", city="الرياض", purpose="للبيع", property_type="شقة",
            district="الملقا", price_display="400,000", image_count=1,
        )

    def _add_requests(self, count, start=0):
        for i in range(start, start + count):
            customer = Customer.objects.create(name=f"C{i}", phone=f"05{i:08d}")
            PropertyRequest.objects.create(
                customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
                request_type="شراء", city="الرياض", district="الملقا",
            )

    def _get(self, query=""):
        return self.client.get(f"/api/employee/matches/{query}")

    def test_pages_cover_every_request_exactly_once(self):
        self._add_requests(30)
        first = self._get().data
        self.assertEqual(first["count"], 30)
        self.assertEqual(len(first["matches"]), 25)
        self.assertIsNotNone(first["next"])
        self.assertIsNone(first["previous"])

        second = self._get("?page=2").data
        self.assertEqual(len(second["matches"]), 5)
        self.assertIsNone(second["next"])
        ids = [row["id"] for row in first["matches"] + second["matches"]]
        self.assertEqual(len(set(ids)), 30)

    def test_totals_describe_everything_not_just_the_page(self):
        self._add_requests(30)
        data = self._get().data
        self.assertEqual(data["total_matches_found"], 30)
        self.assertEqual(PropertyMatch.objects.count(), 30)

    def test_page_past_the_end_is_not_found(self):
        self._add_requests(1)
        self.assertEqual(self._get("?page=99").status_code, 404)

    def test_query_count_does_not_grow_with_the_list(self):
        self._add_requests(3)
        with CaptureQueriesContext(connection) as few:
            self._get()
        self._add_requests(20, start=3)
        with CaptureQueriesContext(connection) as many:
            self._get()
        self.assertEqual(len(few), len(many))


class MatchListOrderTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s12", password="pw12345678", is_staff=True))
        self.prop = Property.objects.create(
            title="t", external_id="p1", city="الرياض", purpose="للبيع", property_type="شقة",
            district="الملقا", price_display="400,000", image_count=1,
        )

    def _request(self, name):
        customer = Customer.objects.create(name=name, phone=None, external_id=name)
        return PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", city="الرياض", district="الملقا",
        )

    def _set_score(self, request_obj, score):
        match = PropertyMatch.objects.get(request=request_obj)
        match.match_score = score
        match.save()
        refresh_latest_match([request_obj.id])
        return match

    def _ids(self):
        return [row["id"] for row in self.client.get("/api/employee/matches/").data["matches"]]

    def test_highest_score_comes_first_even_if_older(self):
        older, newer = self._request("a"), self._request("b")
        self._set_score(older, 95)
        self._set_score(newer, 70)
        self.assertEqual(self._ids(), [older.id, newer.id])
        self.assertEqual(self.client.get("/api/employee/matches/").data["matches"][0]["best_match_score"], 95)

    def test_a_contacted_match_stops_holding_the_request_at_the_top(self):
        first, second = self._request("a"), self._request("b")
        top = self._set_score(first, 95)
        self._set_score(second, 70)
        response = self.client.patch(f"/api/employee/matches/{top.id}/", {"is_handled": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._ids(), [second.id, first.id])
        first.refresh_from_db()
        self.assertEqual(first.best_match_score, 0)

    def test_score_follows_when_the_only_match_disappears(self):
        request_obj = self._request("a")
        self._set_score(request_obj, 95)
        PropertyMatch.objects.filter(request=request_obj).first().delete()
        request_obj.refresh_from_db()
        self.assertEqual(request_obj.best_match_score, 0)
        self.assertIsNone(request_obj.latest_match_at)
