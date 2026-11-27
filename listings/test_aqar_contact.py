from io import StringIO
from unittest.mock import AsyncMock

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from listings.management.commands.sync_ads_aqar import Command, advertiser_names
from listings.models import Property, SyncCity


def _command():
    command = Command(stdout=StringIO(), stderr=StringIO())
    command.city = SyncCity(name="الرياض", aqar_id=21)
    command._city_map = {}
    command.total_saved = 0
    command.total_updated = 0
    return command


def _detail(user):
    return {"data": {"Listing": {"get": {
        "uri": "شقة-حي-الملقا-الرياض", "content": "وصف", "imgs": [], "extra_unit": [], "user": user,
    }}}}


class AdvertiserNamesTests(APITestCase):
    def test_company_and_person_are_kept_apart(self):
        self.assertEqual(advertiser_names({"company_name": " شركة ", "name": " سعد "}), ("شركة", "سعد"))

    def test_an_individual_has_the_same_name_in_both(self):
        self.assertEqual(advertiser_names({"company_name": None, "name": "سعد"}), ("سعد", "سعد"))
        self.assertEqual(advertiser_names({}), ("", ""))


class AqarEnrichTests(APITestCase):
    def _enrich(self, user, ad_id=1):
        command = _command()
        command._fetch_detail = AsyncMock(return_value=_detail(user))
        async_to_sync(command._enrich_listing)(None, ad_id)

    def test_both_names_are_saved(self):
        prop = Property.objects.create(title="t", external_id="1")
        self._enrich({"company_name": "شركة", "name": "سعد", "phone": 0})
        prop.refresh_from_db()
        self.assertEqual(prop.advertiser_name, "شركة")
        self.assertEqual(prop.agent_name, "سعد")

    def test_a_number_saved_by_an_employee_survives_the_source_sending_zero(self):
        prop = Property.objects.create(
            title="t", external_id="1", advertiser_phone="+966512345678", staff_edited_fields=["advertiser_phone"],
        )
        self._enrich({"company_name": "شركة", "name": "سعد", "phone": 0})
        prop.refresh_from_db()
        self.assertEqual(prop.advertiser_phone, "+966512345678")

    def test_a_blank_name_does_not_wipe_the_stored_one(self):
        prop = Property.objects.create(title="t", external_id="1", agent_name="سعد")
        self._enrich({"company_name": "شركة", "name": "", "phone": 0})
        prop.refresh_from_db()
        self.assertEqual(prop.agent_name, "سعد")


class ExistingListingsTests(APITestCase):
    ITEM = {"category": 0, "price": 1000}

    def _needs_details(self, **fields):
        Property.objects.create(title="t", external_id="1", district="الملقا", **fields)
        return async_to_sync(_command()._save_listing)(self.ITEM, "1")

    def test_a_listing_without_the_persons_name_is_filled_on_its_next_visit(self):
        self.assertTrue(self._needs_details(staff_edited_fields=["images"]))

    def test_one_that_has_it_is_left_alone(self):
        self.assertFalse(self._needs_details(agent_name="سعد", staff_edited_fields=["images"]))

    def test_an_employee_who_cleared_it_is_respected(self):
        self.assertFalse(self._needs_details(staff_edited_fields=["images", "agent_name"]))


class ManualContactEditTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        self.prop = Property.objects.create(title="t", external_id="1", city="الرياض")
        self.url = f"/api/employee/properties/{self.prop.id}/"

    def test_employee_can_save_a_number_they_got_from_the_listing(self):
        response = self.client.patch(self.url, {"advertiser_phone": "0512345678"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.advertiser_phone, "+966512345678")
        self.assertIn("advertiser_phone", self.prop.staff_edited_fields)

    def test_a_bad_number_is_refused_and_blank_clears_it(self):
        self.assertEqual(self.client.patch(self.url, {"agent_phone": "123"}, format="json").status_code, 400)
        Property.objects.filter(id=self.prop.id).update(agent_phone="+966512345678")
        self.assertEqual(self.client.patch(self.url, {"agent_phone": ""}, format="json").status_code, 200)
        self.prop.refresh_from_db()
        self.assertFalse(self.prop.agent_phone)

    def test_visitors_still_do_not_see_it(self):
        self.client.patch(self.url, {"advertiser_phone": "0512345678", "agent_name": "سعد المسؤول"}, format="json")
        self.client.force_authenticate(None)
        text = self.client.get(f"/api/properties/{self.prop.id}/").content.decode()
        self.assertNotIn("512345678", text)
        self.assertNotIn("سعد المسؤول", text)
