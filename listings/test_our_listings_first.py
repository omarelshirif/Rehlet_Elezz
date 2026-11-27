from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APITestCase

from listings.matcher import refresh_latest_match
from listings.models import Customer, Property, PropertyMatch, PropertyRequest


@override_settings(COUNT_CACHE_SECONDS=0)
class OurListingsFirstTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s1", password="pw12345678", is_staff=True))
        self.ours = self._listing("أرض من عندنا", agency=True)
        self.theirs = self._listing("أرض من الموقع")
        # The request with our listing fits it less well.
        self.with_ours = self._request("a")
        self.without = self._request("b")
        self._match(self.with_ours, self.ours, 70)
        self._match(self.with_ours, self.theirs, 75)
        self._match(self.without, self.theirs, 95)
        refresh_latest_match([self.with_ours.id, self.without.id])

    def _listing(self, title, agency=False):
        prop = Property.objects.create(title=title, city="الرياض", district="الخير", is_agency_property=agency)
        prop.images.create(image="properties/images/x.jpg")
        return prop

    def _request(self, name):
        return PropertyRequest.objects.create(
            customer=Customer.objects.create(name=name), purpose="للبيع", property_type="أرض",
            property_category="أرض", city="الرياض", district="الخير",
        )

    def _match(self, request, prop, score):
        PropertyMatch.objects.create(request=request, property=prop, match_score=score)

    def test_smart_list_follows_the_chosen_order_and_can_show_only_requests_ours_fit(self):
        data = self.client.get("/api/employee/matches/").data
        # Best fit first; a request one of our listings fits is not moved to the top.
        self.assertEqual([row["id"] for row in data["matches"]], [self.without.id, self.with_ours.id])
        self.assertEqual([row["our_matches"] for row in data["matches"]], [0, 1])
        self.assertEqual(data["our_requests"], 1)
        self.assertEqual([row["customer_requests"] for row in data["matches"]], [1, 1])
        # Another request of the same customer counts, even one with no matches.
        PropertyRequest.objects.create(customer=self.without.customer, purpose="للبيع", property_type="شقة", city="جدة")
        again = self.client.get("/api/employee/matches/").data
        self.assertEqual([row["customer_requests"] for row in again["matches"]], [2, 1])
        only = self.client.get("/api/employee/matches/?ours=yes").data
        self.assertEqual([row["id"] for row in only["matches"]], [self.with_ours.id])

    def test_request_page_follows_the_chosen_order_and_can_show_only_ours(self):
        url = f"/api/employee/requests/{self.with_ours.id}/matches/"
        data = self.client.get(url).data
        # Best fit first when no order is chosen; ours are not moved to the top.
        self.assertEqual([row["match_score"] for row in data["matches"]], [75, 70])
        self.assertEqual([row["property"]["id"] for row in data["matches"]], [self.theirs.id, self.ours.id])
        newest = self.client.get(url + "?sort=-date").data
        self.assertEqual([row["property"]["id"] for row in newest["matches"]], [self.theirs.id, self.ours.id])
        self.assertEqual(data["our_matches"], 1)
        oldest = self.client.get(url + "?sort=date").data
        self.assertEqual([row["property"]["id"] for row in oldest["matches"]], [self.ours.id, self.theirs.id])
        scores = [row["match_score"] for row in self.client.get(url + "?sort=-score").data["matches"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        only = self.client.get(url + "?ours=yes").data
        self.assertEqual([row["property"]["id"] for row in only["matches"]], [self.ours.id])
