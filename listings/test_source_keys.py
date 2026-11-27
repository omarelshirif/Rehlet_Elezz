import base64
import json
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from listings import source_keys
from listings.management.commands import sync_dealapp_marketing as marketing, sync_requests
from listings.models import SourceKey


def fake_jwt(expires):
    """Shaped like a real key, and worth nothing."""
    part = lambda data: base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")  # noqa: E731
    return f"{part({'alg': 'none'})}.{part({'exp': int(expires.timestamp())})}.made-up-signature"


@override_settings(DEALAPP_TOKEN="from-the-env-file")
class SourceKeyTests(TestCase):
    def test_the_environment_key_is_used_until_one_is_saved_on_the_page(self):
        self.assertEqual(source_keys.get_key(source_keys.DEALAPP), "from-the-env-file")
        self.assertEqual(source_keys.key_status(source_keys.DEALAPP)["origin"], "environment")
        source_keys.save_key(source_keys.DEALAPP, "pasted-on-the-page")
        self.assertEqual(source_keys.get_key(source_keys.DEALAPP), "pasted-on-the-page")
        source_keys.delete_key(source_keys.DEALAPP)
        self.assertEqual(source_keys.get_key(source_keys.DEALAPP), "from-the-env-file")

    def test_a_source_with_no_key_anywhere_has_none(self):
        self.assertEqual(source_keys.get_key(source_keys.HARAJ), "")
        self.assertIsNone(source_keys.all_statuses()[1]["origin"])

    def test_what_was_pasted_is_tidied_or_turned_down(self):
        self.assertEqual(source_keys.clean_key("  Bearer abc.def.ghi \n"), "abc.def.ghi")
        for raw in ("", "   ", None, 12, ["x"], "two words", "x" * (source_keys.MAX_LENGTH + 1)):
            self.assertEqual(source_keys.clean_key(raw), "", raw)

    def test_a_jwt_says_when_it_runs_out_and_other_keys_say_nothing(self):
        soon = timezone.now() + timedelta(days=3)
        self.assertEqual(source_keys.expiry(fake_jwt(soon)).date(), soon.date())
        for value in ("", "plain-key", "a.b", "a.b.c", "x.!!!.y"):
            self.assertIsNone(source_keys.expiry(value), value)
        source_keys.save_key(source_keys.HARAJ, fake_jwt(timezone.now() - timedelta(hours=1)))
        self.assertTrue(source_keys.all_statuses()[1]["expired"])

    def test_a_refusal_is_remembered_until_a_new_key_is_saved(self):
        source_keys.mark_refused(source_keys.DEALAPP)
        status = source_keys.key_status(source_keys.DEALAPP, SourceKey.objects.get(source=source_keys.DEALAPP))
        self.assertIsNotNone(status["refused_at"])
        # The refusal was of the environment's key: it is still the one in use, and still not saved here.
        self.assertEqual((status["origin"], source_keys.get_key(source_keys.DEALAPP)), ("environment", "from-the-env-file"))
        source_keys.save_key(source_keys.DEALAPP, "a-new-one")
        self.assertIsNone(SourceKey.objects.get(source=source_keys.DEALAPP).refused_at)

    def test_a_run_reads_the_key_saved_since_the_platform_started(self):
        used = []

        async def fake_fetch(command, cutoff, limit=None):
            used.append(command.TOKEN)

        source_keys.save_key(source_keys.DEALAPP, "saved-while-running")
        with mock.patch.object(sync_requests.Command, "fetch_and_sync", fake_fetch):
            call_command("sync_requests", stdout=StringIO())
        self.assertEqual(used, ["saved-while-running"])

    def test_dealapp_turning_the_key_down_asks_for_a_new_one_on_the_page(self):
        refusal = mock.Mock(status_code=401)
        client = mock.Mock()
        client.get.return_value = refusal
        command = marketing.Command(stdout=StringIO(), stderr=StringIO())
        with self.assertRaisesMessage(CommandError, "احفظ مفتاحًا جديدًا من صفحة المزامنة"):
            command._get(client, "marketing-requests", {"page": 1})
        self.assertIsNotNone(SourceKey.objects.get(source=source_keys.DEALAPP).refused_at)

    @override_settings(DEALAPP_TOKEN="")
    def test_with_no_key_at_all_the_run_says_where_to_put_one(self):
        with self.assertRaisesMessage(CommandError, "أضفه من صفحة المزامنة"):
            call_command("sync_requests", stdout=StringIO())


@override_settings(DEALAPP_TOKEN="from-the-env-file")
class SourceKeyApiTests(APITestCase):
    SECRET = fake_jwt(timezone.now() + timedelta(days=10))

    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="k9", password="pw12345678", is_staff=True))

    def _put(self, source, value):
        return self.client.put(f"/api/employee/sync/keys/{source}/", {"value": value}, format="json")

    def test_a_saved_key_is_never_sent_back(self):
        resp = self._put("haraj", f"Bearer {self.SECRET}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(SourceKey.objects.get(source="haraj").value, self.SECRET)
        status_body = self.client.get("/api/employee/sync/status/")
        for body in (resp, status_body):
            text = json.dumps(body.data, default=str)
            self.assertNotIn(self.SECRET, text)
            self.assertNotIn("from-the-env-file", text)
        haraj = {key["source"]: key for key in status_body.data["keys"]}["haraj"]
        self.assertEqual((haraj["origin"], haraj["expired"], haraj["label"]), ("page", False, "حراج"))
        self.assertIsNotNone(haraj["expires_at"])
        self.assertNotIn("value", haraj)

    def test_every_source_that_needs_a_key_is_listed_and_no_other(self):
        keys = self.client.get("/api/employee/sync/status/").data["keys"]
        self.assertEqual([key["source"] for key in keys], ["dealapp", "haraj"])
        self.assertEqual([key["origin"] for key in keys], ["environment", None])

    def test_deleting_goes_back_to_what_was_there_before(self):
        self._put("dealapp", "pasted")
        resp = self.client.delete("/api/employee/sync/keys/dealapp/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["keys"][0]["origin"], "environment")
        self.assertFalse(SourceKey.objects.exists())

    def test_bad_input_and_unknown_sources_change_nothing(self):
        for value in ("", "two words", None, 5):
            self.assertEqual(self._put("haraj", value).status_code, 400, value)
        self.assertEqual(self._put("aqar", "x").status_code, 404)
        self.assertEqual(self.client.delete("/api/employee/sync/keys/aqar/").status_code, 404)
        self.assertEqual(self.client.get("/api/employee/sync/keys/haraj/").status_code, 405)
        self.assertFalse(SourceKey.objects.exists())

    def test_keys_are_for_staff_only(self):
        self.client.force_authenticate(User.objects.create_user(username="k10", password="pw12345678"))
        self.assertEqual(self._put("haraj", "x").status_code, 403)
        self.assertEqual(self.client.delete("/api/employee/sync/keys/haraj/").status_code, 403)
        self.assertFalse(SourceKey.objects.exists())
