import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APITestCase

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from listings import haraj_phones, haraj_web
from listings.management.commands.pull_haraj_phones import Command as PullCommand
from listings.models import Customer, HarajContactPress, Property, PropertyMatch, PropertyRequest
from listings.phones import pulled_today

from listings.haraj_web import ContactFailed, NotSignedIn


class FakeResponse:
    def __init__(self, contact, url="https://graphql.haraj.com.sa/?queryName=postContact&clientId=x"):
        self.url, self.contact = url, contact

    def json(self):
        return {"data": {"postContact": self.contact}}


class FakePage:
    """A Haraj post page: pressing the button makes Haraj answer, or opens the sign-in box."""

    def __init__(self, contact=None, signed_in=True, has_button=True):
        self.contact, self.signed_in, self.has_button = contact, signed_in, has_button
        self.listeners, self.opened, self.pressed = [], None, 0

    def on(self, event, listener):
        self.listeners.append(listener)

    def remove_listener(self, event, listener):
        self.listeners.remove(listener)

    def goto(self, url, **kwargs):
        self.opened = url

    def wait_for_timeout(self, milliseconds):
        pass

    def get_by_role(self, role, name, exact):
        page = self

        class Button:
            first = None

            def wait_for(self, **kwargs):
                if not page.has_button:
                    raise TimeoutError("no button")

            def click(self):
                page.pressed += 1
                if page.signed_in:
                    for listener in list(page.listeners):
                        listener(FakeResponse(page.contact))

        button = Button()
        button.first = button
        return button

    def get_by_text(self, text, exact=False):
        page = self

        class Words:
            first = None

            def is_visible(self):
                return page.pressed > 0 and not page.signed_in

        words = Words()
        words.first = words
        return words


class HarajWindowTests(TestCase):
    def test_the_post_is_opened_and_its_button_pressed_once(self):
        page = FakePage({"contactText": "x", "contactMobile": "0562354842"})
        self.assertEqual(haraj_web._contact(page, "193510927"), "0562354842")
        self.assertEqual((page.opened, page.pressed), ("https://haraj.com.sa/11193510927/", 1))
        self.assertEqual(page.listeners, [])

    def test_a_signed_out_window_asks_to_sign_in_there(self):
        with mock.patch.object(haraj_web, "SIGN_IN_GRACE_SECONDS", 0), self.assertRaises(NotSignedIn):
            haraj_web._contact(FakePage(signed_in=False), "1")
        with self.assertRaises(NotSignedIn):
            haraj_web._contact(FakePage({"contactText": "يجب تسجيل الدخول للتواصل", "contactMobile": None}), "1")

    def test_a_post_that_is_gone_or_gives_no_number_says_so(self):
        with self.assertRaises(ContactFailed) as gone:
            haraj_web._contact(FakePage(has_button=False), "1")
        self.assertIn("غير متاح", str(gone.exception))
        with self.assertRaises(ContactFailed) as silent:
            haraj_web._contact(FakePage({"contactText": "المعلن أخفى رقمه", "contactMobile": None}), "1")
        self.assertIn("المعلن أخفى رقمه", str(silent.exception))


class PullPostPhoneTests(TestCase):
    def _pull(self, external_id="haraj-193510927", **window):
        with mock.patch.object(haraj_phones, "contact_number", **window) as asked:
            return haraj_phones.pull_post_phone(external_id), asked

    def test_the_number_from_the_window_is_saved_in_our_form(self):
        result, asked = self._pull(return_value="0562354842")
        self.assertEqual(result, ("+966562354842", ""))
        asked.assert_called_once_with("193510927")

    def test_only_haraj_posts_are_asked_about(self):
        for external_id in ("193510927", "a" * 24, None, "haraj-", "haraj-abc"):
            (phone, _), asked = self._pull(external_id, return_value="0562354842")
            self.assertIsNone(phone, external_id)
            asked.assert_not_called()

    def test_each_press_haraj_answered_is_recorded_and_others_are_not(self):
        self._pull(return_value="0562354842")
        self.assertTrue(HarajContactPress.objects.get(external_id="haraj-193510927").found)
        refused = ContactFailed("المعلن أخفى رقمه")
        refused.pressed = True
        self._pull("haraj-2", side_effect=refused)
        self.assertFalse(HarajContactPress.objects.get(external_id="haraj-2").found)
        # Signed out, or the window didn't open: Haraj was never asked.
        self._pull("haraj-3", side_effect=NotSignedIn("سجّل دخول حراج"))
        self._pull("haraj-4", side_effect=ContactFailed("تعذر تشغيل نافذة حراج"))
        self.assertEqual(HarajContactPress.objects.count(), 2)
        self.assertEqual(haraj_phones.presses_today(), 2)

    def test_why_no_number_came_is_passed_on(self):
        (phone, problem), _ = self._pull(side_effect=NotSignedIn("سجّل دخول حراج"))
        self.assertEqual((phone, problem), (None, "سجّل دخول حراج"))
        (phone, problem), _ = self._pull(return_value="0")
        self.assertIsNone(phone)
        self.assertTrue(problem)


class PullPhoneButtonsTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="h1", password="pw12345678", is_staff=True))
        self.prop = Property.objects.create(title="t", external_id="haraj-55", city="الرياض")
        customer = Customer.objects.create(name="abu_fahad", external_id="haraj-901")
        self.request_obj = PropertyRequest.objects.create(
            customer=customer, external_id="haraj-77", purpose="للإيجار", property_type="شقة", city="الرياض", district="x",
        )

    def _press(self, url, result):
        with mock.patch("listings.api.views.pull_post_phone", return_value=result) as pull:
            return self.client.post(url), pull

    def test_a_listing_number_is_saved_and_not_asked_for_twice(self):
        url = f"/api/employee/properties/{self.prop.id}/pull-phone/"
        response, pull = self._press(url, ("+966562354842", ""))
        self.assertEqual((response.status_code, response.data), (200, {"phone": "+966562354842"}))
        pull.assert_called_once_with("haraj-55")
        self.assertEqual(Property.objects.get(pk=self.prop.pk).advertiser_phone, "+966562354842")
        response, pull = self._press(url, ("+966500000000", ""))
        self.assertEqual(response.data, {"phone": "+966562354842"})
        pull.assert_not_called()

    def test_a_listing_that_haraj_gives_no_number_for_says_why(self):
        response, _ = self._press(f"/api/employee/properties/{self.prop.id}/pull-phone/", (None, "حراج لم يرجّع رقمًا"))
        self.assertEqual((response.status_code, response.data["detail"]), (502, "حراج لم يرجّع رقمًا"))
        self.assertIsNone(Property.objects.get(pk=self.prop.pk).advertiser_phone)

    def test_listings_from_other_sources_have_no_haraj_number(self):
        other = Property.objects.create(title="t", external_id="123456", city="الرياض")
        response, pull = self._press(f"/api/employee/properties/{other.id}/pull-phone/", ("+966562354842", ""))
        self.assertEqual(response.status_code, 400)
        pull.assert_not_called()

    def test_a_request_number_becomes_the_customer_number(self):
        response, pull = self._press(f"/api/employee/requests/{self.request_obj.id}/pull-phone/", ("+966562354842", ""))
        self.assertEqual((response.status_code, response.data), (200, {"phone": "+966562354842"}))
        pull.assert_called_once_with("haraj-77")
        customer = Customer.objects.get(external_id="haraj-901")
        self.assertEqual(customer.phone, "+966562354842")
        self.assertIsNotNone(customer.phone_pulled_at)

    def test_only_staff_may_ask(self):
        self.client.force_authenticate(User.objects.create_user(username="h2", password="pw12345678"))
        response, pull = self._press(f"/api/employee/properties/{self.prop.id}/pull-phone/", ("+966562354842", ""))
        self.assertEqual(response.status_code, 403)
        pull.assert_not_called()
        self.assertNotIn("phone", json.dumps(response.data, default=str))


class HourlyPassTests(TestCase):
    """The customers behind open Haraj requests get their numbers, a few at a time."""

    def setUp(self):
        self.wait = mock.patch.object(PullCommand, "WAIT_SECONDS", (0, 0))
        self.wait.start()
        self.addCleanup(self.wait.stop)
        self.number = 0

    def _listing(self, post, **fields):
        listing = Property.objects.create(title="t", external_id=post, city="جدة", **fields)
        listing.images.create(image="properties/images/x.jpg")
        return listing

    def _request(self, post, phone=None):
        self.number += 1
        customer = Customer.objects.create(name=f"c{self.number}", phone=phone, external_id=f"haraj-9{self.number}")
        return PropertyRequest.objects.create(
            customer=customer, external_id=post, purpose="للبيع", property_type="شقة", city="مكة", district="x",
        )

    def _match(self, request_obj, listing, score=90, **marks):
        return PropertyMatch.objects.create(request=request_obj, property=listing, match_score=score, **marks)

    def _run(self, **window):
        out = StringIO()
        with mock.patch.object(haraj_phones, "contact_number", **window) as asked:
            call_command("pull_haraj_phones", stdout=out)
        return out.getvalue(), asked

    def test_every_open_request_gets_its_number_the_newest_first(self):
        now = timezone.now()
        matched_old, older = self._request("haraj-21"), self._request("haraj-22")
        today, yesterday = self._request("haraj-23"), self._request("haraj-24")
        self._match(matched_old, self._listing("555"), 95)  # a good match does not put an old request ahead
        for request_obj, days in ((matched_old, 9), (older, 3), (today, 0), (yesterday, 1)):
            PropertyRequest.objects.filter(pk=request_obj.pk).update(requested_at=now - timedelta(days=days))
        output, asked = self._run(side_effect=["0562354841", "0562354842", "0562354843", "0562354844"])
        self.assertEqual([call.args[0] for call in asked.call_args_list], ["23", "24", "22", "21"])
        self.assertEqual(Customer.objects.get(pk=today.customer_id).phone, "+966562354841")
        self.assertEqual(Customer.objects.get(pk=matched_old.customer_id).phone, "+966562354844")
        self.assertIn("أرقام حراج: سُحب 4", output)

    def test_listings_are_left_to_their_button(self):
        ours = self._request("site-1", phone="0500000001")
        listing = self._listing("haraj-11")
        self._match(ours, listing, 95)
        output, asked = self._run(return_value="0562354842")
        asked.assert_not_called()
        self.assertIsNone(Property.objects.get(pk=listing.pk).advertiser_phone)
        self.assertIn("كل طلبات حراج", output)

    def test_requests_already_done_or_closed_are_left_alone(self):
        self._request("haraj-21", phone="0500000002")                      # has a number
        pressed = self._request("haraj-22")                                 # asked before, no number came
        HarajContactPress.objects.create(external_id=pressed.external_id, asked_at=timezone.now())
        closed = self._request("haraj-23")
        PropertyRequest.objects.filter(pk=closed.pk).update(is_active=False)
        hidden = self._request("haraj-24")
        PropertyRequest.objects.filter(pk=hidden.pk).update(hidden_by_staff=True)
        self._request("b" * 24)                                             # not from Haraj
        _, asked = self._run(return_value="0562354842")
        asked.assert_not_called()

    def test_a_customer_with_two_requests_is_asked_about_once(self):
        first = self._request("haraj-21")
        PropertyRequest.objects.create(
            customer=first.customer, external_id="haraj-22", purpose="للبيع", property_type="شقة", city="مكة", district="x",
        )
        _, asked = self._run(return_value="0562354842")
        self.assertEqual(asked.call_count, 1)

    @override_settings(HARAJ_PHONE_DAILY_LIMIT=2)
    def test_the_daily_limit_counts_every_press(self):
        for post in ("haraj-21", "haraj-22", "haraj-23"):
            self._request(post)
        _, asked = self._run(side_effect=["0562354841", "0562354842", "0562354843"])
        self.assertEqual(asked.call_count, 2)
        output, asked = self._run(return_value="0562354849")
        asked.assert_not_called()
        self.assertIn("حد أرقام حراج", output)

    def test_a_signed_out_window_ends_the_pass_at_once(self):
        for post in ("haraj-21", "haraj-22"):
            self._request(post)
        # A pass that had to stop shows as failed on the sync page, with the reason.
        with mock.patch.object(haraj_phones, "contact_number", side_effect=NotSignedIn(haraj_web.SIGN_IN_FIRST)) as asked,                 self.assertRaisesMessage(CommandError, "غير مسجّلة"):
            call_command("pull_haraj_phones", stdout=StringIO())
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(HarajContactPress.objects.count(), 0)

    @override_settings(HARAJ_PULL_PHONES=False)
    def test_it_can_be_turned_off(self):
        self._request("haraj-21")
        _, asked = self._run(return_value="0562354842")
        asked.assert_not_called()

    def test_haraj_numbers_do_not_use_up_dealapp_s_daily_limit(self):
        wanted = self._request("haraj-21")
        self._match(wanted, self._listing("555"), 80)
        self._run(return_value="0562354842")
        self.assertIsNotNone(Customer.objects.get(pk=wanted.customer_id).phone_pulled_at)
        self.assertEqual(pulled_today().count(), 0)
