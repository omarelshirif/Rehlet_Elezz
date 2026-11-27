from unittest import mock

from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from listings.models import PropertyMatch
from listings.test_whatsapp_sending import make_listing, make_request
from listings.whatsapp_web import NotLinked, SendFailed

SEND = "listings.api.views.send_now"


class DirectSendTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user("staff", password="pw12345678", is_staff=True)
        self.client.force_authenticate(self.staff)
        self.request_obj = make_request(external_id="a" * 24)
        make_listing(1)
        self.match = PropertyMatch.objects.get(request=self.request_obj)
        self.url = f"/api/employee/matches/{self.match.id}/send-whatsapp/"

    def test_one_press_sends_this_listing_and_records_who_sent_it(self):
        with mock.patch(SEND, return_value=0) as send:
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 200)
        phone, message, images, videos = send.call_args.args
        self.assertEqual(phone, self.request_obj.customer.phone)
        self.assertIn("وجدنا عقارًا مناسبًا لك", message)
        self.assertEqual((images, videos), ([], []))
        self.match.refresh_from_db()
        self.assertTrue(self.match.is_sent_to_customer)
        self.assertEqual(self.match.sent_by, self.staff)
        self.assertIsNotNone(self.match.sent_at)

    def test_a_failed_send_is_not_marked_sent_and_says_why(self):
        with mock.patch(SEND, side_effect=SendFailed("السبب")):
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.data["detail"], "السبب")
        self.match.refresh_from_db()
        self.assertFalse(self.match.is_sent_to_customer)

    def test_an_unlinked_window_asks_for_the_code_to_be_scanned(self):
        with mock.patch(SEND, side_effect=NotLinked("امسح الكود")):
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 409)
        self.match.refresh_from_db()
        self.assertFalse(self.match.is_sent_to_customer)

    def test_a_customer_without_a_number_gets_nothing(self):
        self.request_obj.customer.phone = None
        self.request_obj.customer.save()
        with mock.patch(SEND) as send:
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        send.assert_not_called()

    def test_photos_of_another_listing_are_left_out(self):
        other = make_listing(2)
        foreign = other.images.create(image="properties/other.jpg")
        with mock.patch(SEND, return_value=0) as send:
            self.client.post(self.url, {"image_ids": [foreign.id]}, format="json")
        self.assertEqual(send.call_args.args[2], [])

    def test_only_staff_can_send(self):
        self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
        with mock.patch(SEND) as send:
            response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 403)
        send.assert_not_called()
