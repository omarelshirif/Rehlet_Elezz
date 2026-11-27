from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from listings.models import Customer, Property, PropertyMatch, PropertyRequest


class PropertyMatchesTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s1", password="pw12345678", is_staff=True))
        # No photos on purpose: on its own page a listing shows its requests anyway.
        self.prop = Property.objects.create(title="أرض", district="الخير", city="الرياض", is_agency_property=True)
        self.url = f"/api/employee/properties/{self.prop.id}/matches/"

    def _match(self, score, phone=None, active=True, sent=False, serious=False):
        customer = Customer.objects.create(name=f"c{score}{phone}", phone=phone)
        request = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="أرض", property_category="أرض",
            city="الرياض", district="الخير", is_active=active, is_serious=serious,
        )
        return PropertyMatch.objects.create(request=request, property=self.prop, match_score=score, is_sent_to_customer=sent)

    def test_lists_open_requests_best_first_with_a_way_to_send(self):
        good = self._match(90, phone="0500000011")
        serious = self._match(70, serious=True)
        weak_but_sent = self._match(40, sent=True)
        self._match(40)  # weak and untouched: hidden
        self._match(95, active=False)  # closed request: hidden
        data = self.client.get(self.url).data
        self.assertEqual([row["id"] for row in data["matches"]], [good.id, serious.id, weak_but_sent.id])
        self.assertEqual((data["total"], data["sent"]), (3, 1))
        first = data["matches"][0]
        self.assertTrue(first["whatsapp_link"].startswith("https://web.whatsapp.com/send"))
        self.assertIn("identity", first["request"]["customer"])
        self.assertNotIn("property", first)
        self.assertIsNone(data["matches"][1]["whatsapp_link"])  # no phone: reached through DealApp

    def test_staff_only(self):
        self.client.force_authenticate(User.objects.create_user(username="c1", password="pw12345678"))
        self.assertEqual(self.client.get(self.url).status_code, 403)
