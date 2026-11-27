from unittest import mock

from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from listings.clipboard import ClipboardUnavailable
from listings.models import Property

URL = "/api/employee/photos/copy/"


class CopyPhotosTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s1", password="pw12345678", is_staff=True))
        prop = Property.objects.create(title="t", external_id="x1", city="الرياض")
        self.images = [prop.images.create(image=f"properties/images/p{n}.jpg") for n in range(3)]

    def test_copies_the_chosen_photos_in_the_order_given(self):
        first, _, third = self.images
        with mock.patch("listings.api.views.copy_photos", return_value=2) as copy:
            res = self.client.post(URL, {"image_ids": [third.id, first.id, third.id, 999]}, format="json")
        self.assertEqual((res.status_code, res.data["copied"]), (200, 2))
        self.assertEqual(copy.call_args.args[0], [third, first])

    def test_rejects_anything_but_a_short_list_of_ids(self):
        for body in ({}, {"image_ids": []}, {"image_ids": ["1"]}, {"image_ids": [True]}, {"image_ids": list(range(1, 32))}):
            with mock.patch("listings.api.views.copy_photos") as copy:
                self.assertEqual(self.client.post(URL, body, format="json").status_code, 400, body)
            copy.assert_not_called()

    def test_says_so_when_the_clipboard_cannot_be_used(self):
        with mock.patch("listings.api.views.copy_photos", side_effect=ClipboardUnavailable("x")):
            self.assertEqual(self.client.post(URL, {"image_ids": [self.images[0].id]}, format="json").status_code, 503)

    def test_staff_only(self):
        self.client.force_authenticate(User.objects.create_user(username="c1", password="pw12345678"))
        self.assertEqual(self.client.post(URL, {"image_ids": [self.images[0].id]}, format="json").status_code, 403)

    def test_a_send_button_also_asks_for_the_paste(self):
        with mock.patch("listings.api.views.copy_photos", return_value=1), \
                mock.patch("listings.api.views.paste_into_whatsapp_later") as paste:
            plain = self.client.post(URL, {"image_ids": [self.images[0].id]}, format="json")
            paste.assert_not_called()
            sent = self.client.post(URL, {"image_ids": [self.images[0].id], "paste": True}, format="json")
        paste.assert_called_once()
        self.assertEqual((plain.data["pasting"], sent.data["pasting"]), (False, True))
