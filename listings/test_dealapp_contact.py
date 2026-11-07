from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from collections import Counter

from listings.management.commands.sync_ads import describe_item_errors, responsible_contact
from listings.models import Property


class ResponsibleContactTests(APITestCase):
    def test_name_and_phone_are_taken_from_the_license(self):
        contact = responsible_contact({"responsibleEmployeeName": " سعد ", "responsibleEmployeePhoneNumber": "0512345678"})
        self.assertEqual(contact, {"agent_name": "سعد", "agent_phone": "+966512345678"})

    def test_a_hidden_or_missing_phone_is_not_stored(self):
        self.assertEqual(responsible_contact({"responsibleEmployeeName": "سعد", "responsibleEmployeePhoneNumber": "0"}), {"agent_name": "سعد"})
        self.assertEqual(responsible_contact({}), {})

    def test_a_blank_source_does_not_wipe_what_is_stored(self):
        prop = Property.objects.create(title="t", external_id="1", agent_name="سعد", agent_phone="+966512345678")
        Property.objects.update_or_create(external_id="1", defaults={"title": "t2", **responsible_contact({})})
        prop.refresh_from_db()
        self.assertEqual((prop.agent_name, prop.agent_phone), ("سعد", "+966512345678"))

    def test_a_staff_correction_is_kept(self):
        prop = Property.objects.create(title="t", external_id="1", agent_name="تصحيح موظف", staff_edited_fields=["agent_name"])
        Property.objects.update_or_create(
            external_id="1",
            defaults=responsible_contact({"responsibleEmployeeName": "سعد", "responsibleEmployeePhoneNumber": "0512345678"}),
        )
        prop.refresh_from_db()
        self.assertEqual(prop.agent_name, "تصحيح موظف")
        self.assertEqual(prop.agent_phone, "+966512345678")


class ContactVisibilityTests(APITestCase):
    def setUp(self):
        self.prop = Property.objects.create(
            title="t", external_id="1", city="الرياض", is_agency_property=False,
            agent_name="سعد المسؤول", agent_phone="+966512345678", link="https://dealapp.sa/ar/ad-details/1",
        )

    def test_visitors_never_see_it(self):
        for path in (f"/api/properties/{self.prop.id}/", "/api/properties/?source=customers"):
            text = self.client.get(path).content.decode()
            self.assertNotIn("سعد المسؤول", text, path)
            self.assertNotIn("512345678", text, path)
            self.assertNotIn("dealapp.sa", text, path)

    def test_employees_see_it_with_the_source_link(self):
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        data = self.client.get(f"/api/employee/properties/{self.prop.id}/").data
        self.assertEqual(data["agent_name"], "سعد المسؤول")
        self.assertEqual(data["agent_phone"], "+966512345678")
        self.assertEqual(data["link"], "https://dealapp.sa/ar/ad-details/1")


class ItemErrorSummaryTests(APITestCase):
    def test_most_common_problem_comes_first(self):
        errors = Counter({"ValueError": 5, "HTTP 429": 100})
        self.assertEqual(describe_item_errors(errors), "HTTP 429: 100، ValueError: 5")
