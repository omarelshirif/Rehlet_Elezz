from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from listings.matcher import MIN_VISIBLE_SCORE
from listings.models import Customer, Property, PropertyMatch, PropertyRequest, PropertyVideo


class MatchVisibilityTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s7", password="pw12345678", is_staff=True))
        customer = Customer.objects.create(name="Buyer", phone="0500000021")
        self.request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
            request_type="شراء", city="الرياض", district="الملقا", max_price=500000,
        )
        common = dict(city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا", image_count=1)
        self.good = self._match(Property.objects.create(title="fits", external_id="v1", price_display="400,000", **common))
        self.weak = self._match(Property.objects.create(title="far over", external_id="v2", price_display="5,000,000", **common))
        self.url = f"/api/employee/requests/{self.request_obj.id}/matches/"

    def _match(self, prop):
        return PropertyMatch.objects.get(request=self.request_obj, property=prop)

    def _ids(self, data):
        return [m["id"] for m in data["matches"]]

    def test_scores_fall_on_either_side_of_the_limit(self):
        self.assertGreaterEqual(self.good.match_score, MIN_VISIBLE_SCORE)
        self.assertLess(self.weak.match_score, MIN_VISIBLE_SCORE)

    def test_weak_match_is_hidden_by_default_and_available_on_request(self):
        data = self.client.get(self.url).data
        self.assertEqual(self._ids(data), [self.good.id])
        self.assertEqual(data["total_matches"], 1)
        self.assertEqual(data["hidden_matches"], 1)

        data = self.client.get(self.url + "?show=all").data
        self.assertEqual(set(self._ids(data)), {self.good.id, self.weak.id})
        self.assertTrue(PropertyMatch.objects.filter(pk=self.weak.pk).exists())

    def test_list_and_dashboard_count_only_visible_matches(self):
        data = self.client.get("/api/employee/matches/").data
        self.assertEqual(data["total_matches_found"], 1)
        self.assertEqual(data["matches"][0]["total_matches"], 1)
        self.assertEqual(self.client.get("/api/employee/dashboard/").data["smart_matches_count"], 1)

    def test_request_with_only_weak_matches_leaves_the_list(self):
        PropertyMatch.objects.filter(pk=self.good.pk).delete()
        self.assertEqual(self.client.get("/api/employee/matches/").data["matches"], [])

    def test_match_someone_worked_on_stays_visible(self):
        self.client.patch(f"/api/employee/matches/{self.weak.id}/", {"is_sent_to_customer": True}, format="json")
        self.assertIn(self.weak.id, self._ids(self.client.get(self.url).data))
        self.assertEqual(self.client.get(self.url).data["hidden_matches"], 0)


class LandWithoutPhotosTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s8", password="pw12345678", is_staff=True))
        customer = Customer.objects.create(name="Buyer", phone="0500000022")
        common = dict(city="الرياض", purpose="للبيع", district="الملقا", price_display="400,000", image_count=0)
        self.land_request = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="أرض", request_type="شراء",
            city="الرياض", district="الملقا", max_price=500000,
        )
        self.flat_request = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", request_type="شراء",
            city="الرياض", district="الملقا", max_price=500000,
        )
        self.land = Property.objects.create(title="land", external_id="l1", property_type="أرض سكنية", **common)
        self.flat = Property.objects.create(title="flat", external_id="l2", property_type="شقة", **common)

    def _shown(self, request_obj):
        data = self.client.get(f"/api/employee/requests/{request_obj.id}/matches/").data
        return [match["property"]["id"] for match in data["matches"]]

    def test_land_shows_without_photos_and_other_listings_do_not(self):
        self.assertEqual(self._shown(self.land_request), [self.land.id])
        self.assertEqual(self._shown(self.flat_request), [])
        self.land_request.refresh_from_db()
        self.flat_request.refresh_from_db()
        self.assertEqual((self.land_request.visible_matches, self.flat_request.visible_matches), (1, 0))

    def test_a_video_shows_a_listing_without_photos_and_its_loss_hides_it_again(self):
        video = PropertyVideo.objects.create(property=self.flat, video="a.mp4")
        self.assertEqual(self._shown(self.flat_request), [self.flat.id])
        self.flat_request.refresh_from_db()
        self.assertEqual(self.flat_request.visible_matches, 1)

        video.delete()
        self.assertEqual(self._shown(self.flat_request), [])
        self.flat_request.refresh_from_db()
        self.assertEqual(self.flat_request.visible_matches, 0)


class MatchStatusTests(APITestCase):
    def setUp(self):
        customer = Customer.objects.create(name="Buyer", phone="0500000022")
        request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
            request_type="شراء", city="الرياض", district="الملقا",
        )
        prop = Property.objects.create(
            title="t", external_id="v3", city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
            image_count=1,
        )
        self.match = PropertyMatch.objects.get(request=request_obj, property=prop)
        self.url = f"/api/employee/matches/{self.match.id}/"
        self.staff = User.objects.create_user(username="s8", password="pw12345678", is_staff=True)

    def test_marks_can_be_set_and_cleared(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.patch(self.url, {"is_handled": True}, format="json").status_code, 200)
        self.match.refresh_from_db()
        self.assertTrue(self.match.is_handled)
        self.assertFalse(self.match.is_sent_to_customer)

        self.client.patch(self.url, {"is_handled": False}, format="json")
        self.match.refresh_from_db()
        self.assertFalse(self.match.is_handled)

    def test_pending_count_drops_when_a_match_is_marked(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/employee/matches/").data["matches"][0]["pending_matches"], 1)
        self.client.patch(self.url, {"is_handled": True}, format="json")
        self.assertEqual(self.client.get("/api/employee/matches/").data["matches"][0]["pending_matches"], 0)

    def test_other_fields_cannot_be_changed(self):
        self.client.force_authenticate(self.staff)
        before = self.match.match_score
        self.client.patch(self.url, {"match_score": 1, "is_handled": True}, format="json")
        self.match.refresh_from_db()
        self.assertEqual(self.match.match_score, before)

    def test_staff_only(self):
        self.assertEqual(self.client.patch(self.url, {"is_handled": True}, format="json").status_code, 401)
        self.client.force_authenticate(User.objects.create_user(username="plain3", password="pw12345678"))
        self.assertEqual(self.client.patch(self.url, {"is_handled": True}, format="json").status_code, 403)
        self.match.refresh_from_db()
        self.assertFalse(self.match.is_handled)
