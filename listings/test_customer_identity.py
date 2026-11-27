import asyncio
from datetime import datetime, timezone as dt_timezone
from io import StringIO
from unittest import mock

from django.test import SimpleTestCase, TestCase, TransactionTestCase

from listings.api.serializers import CustomerSerializer
from listings.management.commands.check_listings import LIVE, Command as CheckCommand
from listings.management.commands.sync_requests import Command as SyncCommand, client_identity
from listings.models import Customer, PropertyRequest, SyncCity


class ClientIdentityTests(SimpleTestCase):
    def test_reads_what_dealapp_says(self):
        self.assertEqual(client_identity({"role": "CLIENT"}), Customer.SEEKER)
        self.assertEqual(client_identity({"role": "REAL_STATE_AGENT", "agentType": "OWNER"}), Customer.OWNER)
        self.assertEqual(client_identity({"role": "REAL_STATE_AGENT", "agentType": "BROKER"}), Customer.BROKER)

    def test_unknown_when_the_source_does_not_say(self):
        # The request list names agents without saying whether they own or broker.
        for client in ({}, {"role": "REAL_STATE_AGENT"}, {"role": "ADMIN"}, {"role": "REAL_STATE_AGENT", "agentType": "X"}):
            self.assertEqual(client_identity(client), "", client)


def make_request(external_id, client_id="c" * 24):
    return PropertyRequest.objects.create(
        customer=Customer.objects.create(name="عميل", external_id=client_id), external_id=external_id,
        purpose="للبيع", property_type="شقة", property_category="شقق وغرف", city="الرياض", district="الملقا",
    )


class DailyCheckFillsIdentityTests(TestCase):
    def setUp(self):
        self.command = CheckCommand()
        self.command.stdout = StringIO()

    def _check(self, external_id, body):
        response = mock.Mock(status_code=200)
        response.json.return_value = body
        client = mock.Mock()
        client.get.return_value = response
        return self.command._check_dealapp_request(client, "token", external_id)

    def test_an_owner_and_a_broker_are_told_apart_by_the_request_page(self):
        owner, broker = make_request("a" * 24, "1" * 24), make_request("b" * 24, "2" * 24)
        for request, kind in ((owner, "OWNER"), (broker, "BROKER")):
            body = {"data": {"status": "ACTIVE", "client": {"role": "REAL_STATE_AGENT", "agentType": kind}}}
            self.assertEqual(self._check(request.external_id, body), LIVE)
        self.assertEqual(Customer.objects.get(pk=owner.customer_id).identity, Customer.OWNER)
        self.assertEqual(Customer.objects.get(pk=broker.customer_id).identity, Customer.BROKER)

    def test_a_page_that_does_not_say_leaves_it_alone(self):
        request = make_request("a" * 24)
        Customer.objects.filter(pk=request.customer_id).update(identity=Customer.OWNER)
        self._check(request.external_id, {"data": {"status": "ACTIVE", "client": {"role": "REAL_STATE_AGENT"}}})
        self.assertEqual(Customer.objects.get(pk=request.customer_id).identity, Customer.OWNER)

    def test_the_api_sends_it(self):
        self.assertIn("identity", CustomerSerializer(make_request("a" * 24).customer).data)


class RequestSyncFillsIdentityTests(TransactionTestCase):
    # The sync saves through the async ORM on another thread, outside a TestCase transaction.
    def test_a_seeker_is_known_from_the_request_list(self):
        page = {"hasNextNormalPage": False, "data": [{
            "_id": "d" * 24, "createdAt": "2026-11-10T20:49:21.502Z", "purpose": "BUY",
            "city": {"name_ar": "الرياض"}, "propertyType": {"name_ar": "شقة"},
            "client": {"id": "e" * 24, "name": "عميل", "role": "CLIENT"},
        }]}
        command = SyncCommand()
        command.stdout = StringIO()
        command.city = SyncCity(name="الرياض", dealapp_id="a" * 24)
        command.item_errors, command.failure = mock.MagicMock(), None
        with mock.patch.object(SyncCommand, "safe_fetch", mock.AsyncMock(return_value=page)):
            asyncio.run(command.fetch_and_sync(cutoff=datetime(2020, 1, 1, tzinfo=dt_timezone.utc)))
        self.assertEqual(Customer.objects.get(external_id="e" * 24).identity, Customer.SEEKER)


class FillCustomerIdentityTests(TestCase):
    def _run(self, responses):
        from django.core.management import call_command

        replies = []
        for status, body in responses:
            reply = mock.Mock(status_code=status)
            reply.json.return_value = body
            replies.append(reply)
        client = mock.MagicMock()
        client.__enter__.return_value.get.side_effect = replies
        out = StringIO()
        with mock.patch("listings.management.commands.fill_customer_identity.httpx.Client", return_value=client), \
                mock.patch("listings.management.commands.fill_customer_identity.time.sleep"), \
                self.settings(DEALAPP_TOKEN="t"):
            call_command("fill_customer_identity", delay=0, stdout=out)
        return client.__enter__.return_value.get

    def test_asks_once_per_unknown_customer_and_saves_the_answer(self):
        first = make_request("a" * 24, "1" * 24)
        PropertyRequest.objects.create(
            customer=first.customer, external_id="b" * 24, purpose="للبيع", property_type="شقة",
            property_category="شقق وغرف", city="الرياض", district="الملقا",
        )
        known = make_request("c" * 24, "2" * 24)
        Customer.objects.filter(pk=known.customer_id).update(identity=Customer.SEEKER)
        get = self._run([(200, {"data": {"client": {"role": "REAL_STATE_AGENT", "agentType": "BROKER"}}})])
        self.assertEqual(get.call_count, 1)
        self.assertEqual(Customer.objects.get(pk=first.customer_id).identity, Customer.BROKER)

    def test_a_rate_limit_waits_and_asks_again(self):
        request = make_request("a" * 24)
        self._run([(429, {}), (200, {"data": {"client": {"role": "CLIENT"}}})])
        self.assertEqual(Customer.objects.get(pk=request.customer_id).identity, Customer.SEEKER)
