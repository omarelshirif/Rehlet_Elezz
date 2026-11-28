from unittest import mock

import httpx
from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APITestCase

from listings.models import Customer, PropertyRequest

DEALAPP_ID = "a" * 24


def reply(status, body):
    response = mock.Mock(status_code=status)
    response.json.return_value = body
    return response


PAGE = reply(200, {"data": {"status": "ACTIVE", "notificationMethods": ["CHAT", "CALL_PHONE"]}})
NUMBER = reply(200, {"data": {"phone": "0562354842"}})


@override_settings(DEALAPP_TOKEN="t")
class PullPhoneButtonTests(APITestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="عميل", external_id="c" * 24)
        self.item = PropertyRequest.objects.create(
            customer=self.customer, external_id=DEALAPP_ID, purpose="للبيع", property_type="شقة",
            property_category="شقق وغرف", city="الرياض", district="الملقا",
        )
        self.url = f"/api/employee/requests/{self.item.id}/pull-phone/"
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))

    def _post(self, page=PAGE, contact=NUMBER):
        self.get = mock.Mock(side_effect=page if isinstance(page, Exception) else None, return_value=page)
        self.patch = mock.Mock(return_value=contact)
        with mock.patch.object(httpx.Client, "get", self.get), mock.patch.object(httpx.Client, "patch", self.patch):
            return self.client.post(self.url)

    def test_the_number_is_asked_for_and_saved(self):
        response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"phone": "+966562354842"})
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.phone, "+966562354842")
        (url,), kwargs = self.patch.call_args
        self.assertEqual(url, f"https://api.dealapp.sa/production/request/{DEALAPP_ID}/communication-interaction")
        self.assertEqual(kwargs["json"], {"type": "CALL_PHONE", "source": {"page": "requestDetails", "request": DEALAPP_ID}})

    def test_a_customer_with_a_number_is_not_contacted_again(self):
        Customer.objects.filter(pk=self.customer.pk).update(phone="+966500000001")
        self.assertEqual(self._post().data, {"phone": "+966500000001"})
        self.get.assert_not_called()

    def test_dealapps_own_reason_is_shown_when_it_refuses(self):
        refusal = reply(400, {"error": {"message": "برجاء التواصل مع خدمة العملاء", "code": "error.user.underReview"}})
        response = self._post(contact=refusal)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.data["detail"], "ديل أب: برجاء التواصل مع خدمة العملاء")
        self.customer.refresh_from_db()
        self.assertIsNone(self.customer.phone)

    def test_closed_and_chat_only_requests_are_not_contacted(self):
        closed = reply(200, {"data": {"status": "CLOSED_EXPIRED", "notificationMethods": ["CALL_PHONE"]}})
        self.assertEqual(self._post(page=closed).data["detail"], "الطلب مغلق في ديل أب")
        self.patch.assert_not_called()
        chat_only = reply(200, {"data": {"status": "ACTIVE", "notificationMethods": ["CHAT"]}})
        self.assertEqual(self._post(page=chat_only).data["detail"], "العميل يقبل الشات فقط في ديل أب")
        self.patch.assert_not_called()

    def test_an_unreachable_or_hidden_number_is_reported(self):
        self.assertEqual(self._post(page=httpx.ConnectError("x")).data["detail"], "تعذر الاتصال بديل أب")
        hidden = reply(200, {"data": {"phone": "0"}})
        self.assertEqual(self._post(contact=hidden).data["detail"], "لم يُعِد ديل أب رقمًا صالحًا")

    def test_a_number_already_on_file_joins_the_request_to_that_customer(self):
        saad = Customer.objects.create(name="سعد", phone="0562354842")
        response = self._post()
        self.assertEqual(response.data, {"phone": "+966562354842"})
        self.item.refresh_from_db()
        self.assertEqual(self.item.customer_id, saad.pk)
        self.assertFalse(Customer.objects.filter(pk=self.customer.pk).exists())

    def test_a_number_on_another_dealapp_customer_reaches_this_one_too(self):
        saad = Customer.objects.create(name="سعد", phone="0562354842", external_id="another-account")
        response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"phone": "+966562354842", "same_as": {"id": saad.id, "name": "سعد"}})
        # Each source looks its own account up again, so the two stay apart, joined by a mark.
        self.customer.refresh_from_db()
        self.assertEqual((self.customer.phone, self.customer.same_as), (None, saad))
        self.assertEqual(self.customer.reachable_phone, "+966562354842")
        # Asked for once: the number is known from now on.
        self.assertEqual(self._post().data, {"phone": "+966562354842"})
        self.get.assert_not_called()

    def test_only_dealapp_requests_have_a_number_to_ask_for(self):
        PropertyRequest.objects.filter(pk=self.item.pk).update(external_id=None)
        self.assertEqual(self._post().status_code, 400)
        self.get.assert_not_called()

    def test_only_staff_may_ask(self):
        self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
        self.assertEqual(self._post().status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self._post().status_code, 401)
        self.get.assert_not_called()
