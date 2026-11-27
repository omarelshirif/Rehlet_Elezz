from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APITestCase

from listings.api.match_filters import districts_in
from listings.matcher import refresh_latest_match
from listings.models import Customer, Property, PropertyMatch, PropertyRequest


class MatchListFilterTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="f1", password="pw12345678", is_staff=True))
        # Far from every request, so nothing matches by itself; the tests add the matches.
        self.props = [
            Property.objects.create(
                title="t", external_id=f"p{i}", city="جدة", purpose="للبيع", property_type="مستودع",
                district="بعيد", price_display="1", image_count=1,
            )
            for i in range(6)
        ]
        self.rent = self._request("إيجار", "شقة", "الملقا - الياسمين", days_ago=1, scores=[95, 70])
        self.buy = self._request("شراء", "فيلا", "الروضة الشمالية", days_ago=10, scores=[65])
        self.buy_many = self._request("شراء", "شقة", "الروضة - النرجس", days_ago=40, scores=[80, 75, 70, 65, 62])

    def _request(self, request_type, property_type, district, days_ago, scores):
        number = PropertyRequest.objects.count()
        request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name=f"C{number}", phone=f"0590000{number:03d}"),
            purpose="", property_type=property_type, property_category="", request_type=request_type,
            city="الرياض", district=district,
        )
        PropertyRequest.objects.filter(pk=request_obj.pk).update(requested_at=timezone.now() - timedelta(days=days_ago))
        for prop, score in zip(self.props, scores):
            PropertyMatch.objects.create(request=request_obj, property=prop, match_score=score)
        refresh_latest_match([request_obj.pk])
        return request_obj

    def _ids(self, query):
        data = self.client.get(f"/api/employee/matches/?{query}").data
        return {row["id"] for row in data["matches"]}

    def test_each_filter(self):
        self.assertEqual(self._ids("type=إيجار"), {self.rent.id})
        self.assertEqual(self._ids("category=فيلا"), {self.buy.id})
        self.assertEqual(self._ids("city=جدة"), set())
        self.assertEqual(self._ids("score_min=90"), {self.rent.id})
        self.assertEqual(self._ids("score_max=70"), {self.buy.id})
        self.assertEqual(self._ids("count_min=3"), {self.buy_many.id})
        self.assertEqual(self._ids("count_max=2"), {self.rent.id, self.buy.id})

    def test_several_values_in_one_filter_widen_it(self):
        self.assertEqual(self._ids("type=إيجار,شراء"), {self.rent.id, self.buy.id, self.buy_many.id})

    def test_filters_together_narrow_it(self):
        self.assertEqual(self._ids("type=شراء&category=شقة"), {self.buy_many.id})
        self.assertEqual(self._ids("type=شراء&count_max=1"), {self.buy.id})

    def test_district_matches_whole_names(self):
        self.assertEqual(self._ids("district=الروضة"), {self.buy_many.id})
        self.assertEqual(self._ids("district=الياسمين,الروضة الشمالية"), {self.rent.id, self.buy.id})

    def test_date_range(self):
        today = timezone.localdate()
        self.assertEqual(self._ids(f"date_from={today - timedelta(days=7)}"), {self.rent.id})
        self.assertEqual(
            self._ids(f"date_from={today - timedelta(days=60)}&date_to={today - timedelta(days=5)}"),
            {self.buy.id, self.buy_many.id},
        )

    def test_bad_values_are_ignored(self):
        self.assertEqual(len(self._ids("score_min=abc&date_from=yesterday")), 3)

    def test_totals_and_options(self):
        data = self.client.get("/api/employee/matches/?type=شراء").data
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["total_matches_found"], 6)
        options = data["filter_options"]
        self.assertEqual({row["value"]: row["count"] for row in options["types"]}, {"إيجار": 1, "شراء": 2})
        self.assertIn({"value": "الروضة", "count": 1}, options["districts"])
        self.assertIn({"value": "الياسمين", "count": 1}, options["districts"])

    def test_sort_by_number_of_matches(self):
        data = self.client.get("/api/employee/matches/?sort=-count").data
        self.assertEqual([row["id"] for row in data["matches"]], [self.buy_many.id, self.rent.id, self.buy.id])

    def test_stored_count_follows_hidden_matches(self):
        PropertyMatch.objects.filter(request=self.buy_many).first().delete()
        self.buy_many.refresh_from_db()
        self.assertEqual(self.buy_many.visible_matches, 4)


class MatchesNeedPhotosTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="f2", password="pw12345678", is_staff=True))
        self.request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="C", phone="0590000999"),
            purpose="للبيع", property_type="شقة", request_type="شراء", city="الرياض", district="الملقا",
        )
        # Synced listings are saved first and get their photos a moment later.
        self.listing = Property.objects.create(
            title="t", external_id="n1", city="الرياض", purpose="للبيع", property_type="شقة",
            district="الملقا", price_display="400,000",
        )

    def _listed(self):
        self.request_obj.refresh_from_db()
        return self.request_obj.visible_matches, self.client.get("/api/employee/matches/").data["count"]

    def test_listing_without_photos_is_left_out(self):
        self.assertTrue(PropertyMatch.objects.filter(request=self.request_obj).exists())
        self.assertEqual(self._listed(), (0, 0))

    def test_first_photo_brings_the_match_in_and_losing_the_last_takes_it_out(self):
        first = self.listing.images.create(image="a.jpg")
        self.assertEqual(self._listed(), (1, 1))
        second = self.listing.images.create(image="b.jpg")
        first.delete()
        self.assertEqual(self._listed(), (1, 1))
        second.delete()
        self.assertEqual(self._listed(), (0, 0))

    def test_match_someone_worked_on_stays_without_photos(self):
        PropertyMatch.objects.filter(request=self.request_obj).update(is_handled=True)
        refresh_latest_match([self.request_obj.pk])
        self.assertEqual(self._listed(), (1, 1))


class DistrictSplitTests(APITestCase):
    def test_splits_on_the_separators_sources_use(self):
        self.assertEqual(districts_in("الملقا - الياسمين، النرجس,العارض"), ["الملقا", "الياسمين", "النرجس", "العارض"])
        self.assertEqual(districts_in(""), [])
