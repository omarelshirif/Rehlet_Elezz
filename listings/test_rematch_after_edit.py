"""Editing a request or a listing replaces its matches, instead of only adding the new ones."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from listings.matcher import run_pending_matches
from listings.models import Customer, Property, PropertyMatch, PropertyRequest


class RematchAfterEditTests(TestCase):
    def setUp(self):
        customer = Customer.objects.create(name="Buyer", phone="0500000031")
        self.request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
            request_type="شراء", city="الرياض", district="الملقا", max_price=5000000,
        )
        common = dict(city="الرياض", purpose="للبيع", district="الملقا", image_count=1, price_display="400,000")
        self.flat = Property.objects.create(title="flat", external_id="e1", property_type="شقة", **common)
        self.other_flat = Property.objects.create(title="flat 2", external_id="e2", property_type="شقة", **common)
        self.building = Property.objects.create(title="building", external_id="e3", property_type="عمارة", **common)

    def _matched(self):
        return set(PropertyMatch.objects.filter(request=self.request_obj, match_score__gt=0).values_list("property_id", flat=True))

    def _edit_request(self, **fields):
        for name, value in fields.items():
            setattr(self.request_obj, name, value)
        self.request_obj.save()
        run_pending_matches()
        self.request_obj.refresh_from_db()

    def test_a_request_changed_to_another_type_stops_listing_the_old_type(self):
        self.assertEqual(self._matched(), {self.flat.pk, self.other_flat.pk})
        self._edit_request(property_type="عمارة", property_category="عمائر وأبراج")
        self.assertEqual(self._matched(), {self.building.pk})
        self.assertEqual(PropertyMatch.objects.filter(request=self.request_obj).count(), 1)
        self.assertEqual(self.request_obj.visible_matches, 1)

    def test_a_match_that_was_sent_stays_on_file_but_out_of_the_way(self):
        PropertyMatch.objects.filter(property=self.flat).update(is_sent_to_customer=True)
        self._edit_request(property_type="عمارة", property_category="عمائر وأبراج")
        sent = PropertyMatch.objects.get(property=self.flat)
        self.assertEqual(sent.match_score, 0)
        self.assertTrue(sent.is_sent_to_customer)
        self.assertFalse(PropertyMatch.objects.filter(property=self.other_flat).exists())

    def test_a_listing_changed_to_another_type_leaves_the_request(self):
        self.flat.property_type = "فيلا"
        self.flat.save()
        run_pending_matches()
        self.assertEqual(self._matched(), {self.other_flat.pk})

    def test_an_ended_listing_keeps_its_match(self):
        Property.objects.filter(pk=self.flat.pk).update(is_active=False)
        self._edit_request(max_price=6000000)
        self.assertTrue(PropertyMatch.objects.filter(property=self.flat).exists())

    def test_an_ended_listing_of_the_old_type_leaves_too(self):
        Property.objects.filter(pk=self.flat.pk).update(is_active=False)
        self._edit_request(property_type="عمارة")
        self.assertFalse(PropertyMatch.objects.filter(property=self.flat).exists())

    def test_a_synced_request_keeps_what_staff_changed(self):
        PropertyRequest.objects.filter(pk=self.request_obj.pk).update(
            external_id="haraj-1", title="مطلوب شقة للبيع",
        )
        staff = User.objects.create_user("emp", password="pw12345678", is_staff=True)
        client = APIClient()
        client.force_authenticate(staff)
        response = client.patch(
            f"/api/employee/requests/{self.request_obj.pk}/", {"property_type": "عمارة"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.staff_edited_fields, ["property_type"])
        self.assertEqual(self.request_obj.title, "مطلوب عمارة للبيع")

        # The next sync still says a flat; the district it reports is taken, the type is not.
        PropertyRequest.objects.update_or_create(
            external_id="haraj-1",
            defaults={"property_type": "شقة", "title": "مطلوب شقة للبيع", "district": "النرجس"},
        )
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.property_type, "عمارة")
        self.assertEqual(self.request_obj.title, "مطلوب عمارة للبيع")
        self.assertEqual(self.request_obj.district, "النرجس")

    def test_changing_the_purpose_changes_what_the_lists_call_the_request(self):
        PropertyRequest.objects.filter(pk=self.request_obj.pk).update(title="مطلوب شقة للبيع")
        client = APIClient()
        client.force_authenticate(User.objects.create_user("emp2", password="pw12345678", is_staff=True))
        response = client.patch(
            f"/api/employee/requests/{self.request_obj.pk}/", {"purpose": "للإيجار"}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.request_type, "إيجار")
        self.assertEqual(self.request_obj.title, "مطلوب شقة للإيجار")

    def test_changing_the_type_drops_the_category_of_the_old_type(self):
        client = APIClient()
        client.force_authenticate(User.objects.create_user("emp3", password="pw12345678", is_staff=True))
        url = f"/api/employee/requests/{self.request_obj.pk}/"
        self.assertEqual(client.patch(url, {"district": "النرجس"}, format="json").status_code, 200)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.property_category, "شقق وغرف")

        self.assertEqual(client.patch(url, {"property_type": "فيلا"}, format="json").status_code, 200)
        self.request_obj.refresh_from_db()
        self.assertEqual((self.request_obj.property_type, self.request_obj.property_category), ("فيلا", ""))

        both = {"property_type": "عمارة", "property_category": "عمائر وأبراج"}
        self.assertEqual(client.patch(url, both, format="json").status_code, 200)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.property_category, "عمائر وأبراج")

    def test_an_edit_that_changes_nothing_about_the_fit_keeps_every_match(self):
        before = set(PropertyMatch.objects.values_list("id", flat=True))
        self._edit_request(max_price=6000000)
        self.assertEqual(set(PropertyMatch.objects.values_list("id", flat=True)), before)
