from urllib.parse import unquote

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APITestCase

from listings.models import Customer, Property, PropertyMatch, PropertyRequest
from listings.whatsapp import MAX_LISTINGS_PER_MESSAGE


def make_request(name="سعد", phone="0512345678", **fields):
    customer = Customer.objects.create(name=name, phone=phone)
    return PropertyRequest.objects.create(
        customer=customer, purpose="للبيع", property_type="شقة", city="الرياض", district="الملقا", **fields,
    )


def make_listing(number, **fields):
    return Property.objects.create(
        title=f"إعلان {number}", external_id=str(number), city="الرياض", purpose="للبيع", property_type="شقة",
        district="الملقا", price_display=f"{number}00,000", **fields,
    )


class MessageWordingTests(APITestCase):
    def _message(self, request_obj):
        make_listing(1)
        return unquote(PropertyMatch.objects.get(request=request_obj).generate_whatsapp_link())

    def test_a_dealapp_customer_is_told_where_they_asked(self):
        self.assertIn("بناءً على طلبك على ديل أب، وجدنا عقارًا مناسبًا لك:", self._message(make_request(external_id="a" * 24)))

    def test_other_requests_do_not_name_dealapp(self):
        message = self._message(make_request(external_id="site-12"))
        self.assertIn("بناءً على طلبك، وجدنا", message)
        self.assertNotIn("ديل أب", message)

    def test_a_customer_without_a_name_is_not_called_unknown(self):
        message = self._message(make_request(name="عميل غير معروف"))
        self.assertIn("السلام عليكم ورحمة الله\n\nمعك", message)
        self.assertNotIn("غير معروف", message)

    def test_a_named_customer_is_greeted_by_name(self):
        self.assertIn("السلام عليكم ورحمة الله، سعد\n", self._message(make_request()))


class CombinedMessageTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        self.request_obj = make_request(external_id="a" * 24)
        for number in range(1, 4):
            make_listing(number)
        self.matches = list(PropertyMatch.objects.filter(request=self.request_obj).order_by("property__external_id"))
        self.url = f"/api/employee/requests/{self.request_obj.id}/whatsapp-message/"

    def _post(self, **body):
        return self.client.post(self.url, body, format="json")

    def test_several_listings_go_in_one_message_with_one_greeting(self):
        response = self._post(match_ids=[self.matches[1].id, self.matches[0].id])
        self.assertEqual(response.status_code, 200)
        href = response.data["href"]
        self.assertTrue(href.startswith("https://web.whatsapp.com/send?phone=966512345678&text="))
        message = unquote(href)
        self.assertEqual(message.count("السلام عليكم"), 1)
        self.assertIn("وجدنا عقارات مناسبة لك:", message)
        # Numbered in the order chosen.
        self.assertLess(message.index("*1.*"), message.index("200,000 ر.س"))
        self.assertLess(message.index("200,000 ر.س"), message.index("*2.*"))
        self.assertLess(message.index("*2.*"), message.index("100,000 ر.س"))
        self.assertNotIn("300,000", message)

    def test_a_follow_up_does_not_greet_again(self):
        message = unquote(self._post(match_ids=[match.id for match in self.matches[:2]], follow_up=True).data["href"])
        self.assertNotIn("السلام عليكم", message)
        self.assertTrue(message.split("text=")[1].startswith("وهذه عقارات أخرى مناسبة لطلبك:"))

    def test_one_listing_reads_as_a_single_listing(self):
        message = unquote(self._post(match_ids=[self.matches[0].id]).data["href"])
        self.assertIn("وجدنا عقارًا مناسبًا لك:", message)
        self.assertNotIn("*1.*", message)

    def test_nothing_from_the_source_goes_to_the_customer(self):
        Property.objects.filter(external_id="1").update(
            description="اتصل على 0551112222", advertiser_name="شركة المعلن", agent_phone="+966551112222",
            link="https://sa.aqar.fm/x",
        )
        message = unquote(self._post(match_ids=[match.id for match in self.matches]).data["href"])
        for private in ("0551112222", "شركة المعلن", "551112222", "aqar.fm", "إعلان 1"):
            self.assertNotIn(private, message)

    def test_bad_choices_are_refused(self):
        other = make_request(name="منى", phone="0512345600")
        foreign = PropertyMatch.objects.filter(request=other).first()
        too_many = [self.matches[0].id] * (MAX_LISTINGS_PER_MESSAGE + 1)
        for body in ({}, {"match_ids": []}, {"match_ids": ["1"]}, {"match_ids": [foreign.id]}, {"match_ids": too_many}):
            self.assertEqual(self._post(**body).status_code, 400, body)

    def test_a_customer_without_a_number_has_no_message(self):
        Customer.objects.filter(pk=self.request_obj.customer_id).update(phone=None)
        self.assertEqual(self._post(match_ids=[self.matches[0].id]).status_code, 400)

    def test_only_staff_may_ask(self):
        self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
        self.assertEqual(self._post(match_ids=[self.matches[0].id]).status_code, 403)

    @override_settings(FRONTEND_URL="https://example-agency.sa")
    def test_a_public_site_adds_each_listings_page(self):
        message = unquote(self._post(match_ids=[match.id for match in self.matches[:2]]).data["href"])
        for match in self.matches[:2]:
            self.assertIn(f"https://example-agency.sa/properties/{match.property_id}", message)


class SentLogTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user("staff", password="pw12345678", is_staff=True, first_name="نورة")
        self.client.force_authenticate(self.staff)
        self.request_obj = make_request()
        make_listing(1)
        self.match = PropertyMatch.objects.get(request=self.request_obj)

    def _patch(self, **body):
        return self.client.patch(f"/api/employee/matches/{self.match.id}/", body, format="json")

    def test_marking_sent_records_who_and_when(self):
        self.assertEqual(self._patch(is_sent_to_customer=True).status_code, 200)
        self.match.refresh_from_db()
        self.assertEqual(self.match.sent_by, self.staff)
        self.assertIsNotNone(self.match.sent_at)
        row = self.client.get(f"/api/employee/requests/{self.request_obj.id}/matches/?show=all").data["matches"][0]
        self.assertEqual(row["sent_by_name"], "نورة")
        self.assertIsNotNone(row["sent_at"])

    def test_other_changes_leave_the_record_alone(self):
        self._patch(is_sent_to_customer=True)
        self.match.refresh_from_db()
        first = self.match.sent_at
        self.client.force_authenticate(User.objects.create_user("other", password="pw12345678", is_staff=True))
        self._patch(is_handled=True)
        self._patch(is_sent_to_customer=True)
        self.match.refresh_from_db()
        self.assertEqual((self.match.sent_at, self.match.sent_by), (first, self.staff))

    def test_unmarking_clears_it(self):
        self._patch(is_sent_to_customer=True)
        self._patch(is_sent_to_customer=False)
        self.match.refresh_from_db()
        self.assertIsNone(self.match.sent_at)
        self.assertIsNone(self.match.sent_by)
