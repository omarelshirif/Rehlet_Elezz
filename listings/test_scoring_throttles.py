from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle

from listings import matcher
from listings.models import Customer, Property, PropertyMatch, PropertyRequest


def req(min_price=None, max_price=None, area=None, purpose="للبيع"):
    return {"min_price": min_price, "max_price": max_price, "area": area, "purpose": purpose}


def prop(price="0", area=None, purpose="للبيع", period="", days_old=0):
    listed = timezone.now() - timezone.timedelta(days=days_old)
    return {"price_display": price, "area": area, "purpose": purpose, "rent_period": period, "listed_at": listed}


class ScoreTests(SimpleTestCase):
    def test_perfect_fit_is_100(self):
        self.assertEqual(
            matcher.score_match(req(Decimal("400000"), Decimal("600000"), "100 - 200 م²"), prop("500,000", Decimal("150"))),
            100,
        )

    def test_nothing_to_compare_shows_every_listing_newest_first(self):
        self.assertEqual(matcher.score_match(req(), prop()), matcher.UNCOMPARED_CEILING)
        self.assertEqual(matcher.score_match(req(), prop(days_old=400)), matcher.MIN_VISIBLE_SCORE)

    def test_within_budget_and_unknown_show_and_far_over_budget_does_not(self):
        within = matcher.score_match(req(max_price=Decimal("500000")), prop("400,000"))
        unknown = matcher.score_match(req(), prop())
        over = matcher.score_match(req(max_price=Decimal("500000")), prop("900,000"))
        self.assertGreaterEqual(within, matcher.MIN_VISIBLE_SCORE)
        self.assertGreaterEqual(unknown, matcher.MIN_VISIBLE_SCORE)
        self.assertLess(over, matcher.MIN_VISIBLE_SCORE)

    def test_score_falls_gradually_past_the_budget(self):
        budget = req(max_price=Decimal("500000"))
        scores = [matcher.score_match(budget, prop(price)) for price in ("500,000", "510,000", "525,000", "560,000")]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(len(set(scores)), 4)
        self.assertLess(matcher.score_match(budget, prop("600,000")), matcher.MIN_VISIBLE_SCORE)

    def test_a_single_budget_figure_is_a_ceiling(self):
        same = Decimal("500000")
        self.assertEqual(
            matcher.score_match(req(same, same), prop("300,000")),
            matcher.score_match(req(same, same), prop("500,000")),
        )

    def test_real_text_formats_do_not_break_parsing(self):
        for area in ("100 - 200 م²", "150 م²", "٢٠٠", "0 م²", "", None):
            matcher.score_match(req(area=area), prop("سعر السوق", Decimal("150")))
        self.assertIsNone(matcher._property_price(prop("0")))
        self.assertIsNone(matcher._property_price(prop("سعر السوق")))
        self.assertEqual(matcher._property_price(prop("٥٠٠,٠٠٠")), 500000)
        self.assertEqual(matcher._area_range(req(area="100 - 200 م²")), (100, 200))
        self.assertEqual(matcher._area_range(req(area="0 م²")), (None, None))


class RentPeriodTests(SimpleTestCase):
    RENT = "للإيجار"

    def _price(self, price, period=""):
        return matcher._property_price(prop(price, purpose=self.RENT, period=period))

    def test_listing_rent_is_compared_per_year(self):
        self.assertEqual(self._price("5,000", "monthly"), 60000)
        self.assertEqual(self._price("60,000", "annual"), 60000)
        self.assertIsNone(self._price("800", "daily"))

    def test_annual_label_on_a_monthly_sized_rent_is_not_believed(self):
        # Aqar marks nearly everything annual by default.
        self.assertEqual(self._price("2,275", "annual"), 27300)

    def test_rent_without_a_period_is_judged_by_its_size(self):
        self.assertEqual(self._price("2,275"), 27300)
        self.assertEqual(self._price("65,000"), 65000)

    def test_sale_prices_are_left_alone(self):
        self.assertEqual(matcher._property_price(prop("5,000", period="monthly")), 5000)

    def test_monthly_budget_fits_yearly_listing_of_the_same_rent(self):
        monthly_budget = req(max_price=Decimal("5000"), purpose=self.RENT)
        self.assertEqual(matcher._budget_range(monthly_budget), (None, 60000))
        same = matcher.score_match(monthly_budget, prop("60,000", purpose=self.RENT, period="annual"))
        dearer = matcher.score_match(monthly_budget, prop("120,000", purpose=self.RENT, period="annual"))
        self.assertGreater(same, dearer)

    def test_cheap_monthly_listing_can_be_over_a_yearly_budget(self):
        # 2,275 a month is 27,300 a year, which is above 26,000.
        budget = req(max_price=Decimal("26000"), purpose=self.RENT)
        price_gap, _ = matcher._gaps(budget, prop("2,275", purpose=self.RENT, period="monthly"))
        self.assertGreater(price_gap, 0)


class StoredScoreTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Buyer", phone="0500000011")
        self.request_obj = PropertyRequest.objects.create(
            customer=self.customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
            request_type="شراء", city="الرياض", district="الملقا", max_price=500000,
        )
        self.prop = Property.objects.create(
            title="t", external_id="s1", city="الرياض", purpose="للبيع", property_type="شقة",
            district="الملقا", price_display="400,000",
        )

    def _match(self):
        return PropertyMatch.objects.get(request=self.request_obj, property=self.prop)

    def test_new_match_is_scored_on_what_the_request_names(self):
        # Only a budget was named, and the listing is inside it.
        self.assertEqual(self._match().match_score, 100)

    def test_price_change_updates_score_and_keeps_employee_marks(self):
        PropertyMatch.objects.filter(pk=self._match().pk).update(is_handled=True, is_sent_to_customer=True)
        before = self._match().match_score

        self.prop.price_display = "900,000"
        self.prop.save(update_fields=["price_display"])
        matcher.run_pending_matches()

        match = self._match()
        self.assertLess(match.match_score, before)
        self.assertTrue(match.is_handled)
        self.assertTrue(match.is_sent_to_customer)
        self.assertEqual(PropertyMatch.objects.count(), 1)

    def test_describe_match_explains_the_score(self):
        self.assertEqual(matcher.describe_match(self.request_obj, self.prop)[0], "ضمن الميزانية")
        self.prop.price_display = "600,000"
        self.assertEqual(matcher.describe_match(self.request_obj, self.prop)[0], "أعلى من الميزانية 20%")
        self.assertEqual(matcher.describe_match(self.request_obj, self.prop)[1], "المساحة غير محددة")


class MatchesApiTests(APITestCase):
    def test_best_match_comes_first_with_absolute_image_links(self):
        customer = Customer.objects.create(name="Buyer", phone="0500000012")
        request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
            request_type="شراء", city="الرياض", district="الملقا", max_price=500000,
        )
        common = dict(city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا")
        over = Property.objects.create(title="over", external_id="m1", price_display="900,000", **common)
        fits = Property.objects.create(title="fits", external_id="m2", price_display="400,000", **common)
        over.images.create(image="properties/images/x.jpg")

        self.client.force_authenticate(User.objects.create_user(username="s5", password="pw12345678", is_staff=True))
        resp = self.client.get(f"/api/employee/requests/{request_obj.id}/matches/?show=all")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["total_matches"], 2)
        self.assertEqual([m["property"]["id"] for m in resp.data["matches"]], [fits.id, over.id])
        self.assertEqual(resp.data["matches"][0]["price_fit"], "ضمن الميزانية")
        self.assertTrue(resp.data["matches"][1]["property"]["main_image"].startswith("http"))


class ThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(username="victim", password="correct-pass-1")

    def _login(self, username="victim", password="wrong", ip=None):
        extra = {"HTTP_X_FORWARDED_FOR": ip} if ip else {}
        return self.client.post("/api/auth/login/", {"username": username, "password": password}, format="json", **extra)

    def _rates(self, **rates):
        merged = {"public_inquiries": None, "public_requests": None, "register": None, "login": None, "login_username": None, **rates}
        return mock.patch.multiple(SimpleRateThrottle, THROTTLE_RATES=merged)

    def test_guessing_one_account_is_blocked_from_any_ip(self):
        with self._rates(login_username="2/hour"):
            self.assertEqual(self._login(ip="1.1.1.1").status_code, 401)
            self.assertEqual(self._login(ip="2.2.2.2").status_code, 401)
            resp = self._login(ip="3.3.3.3")
        self.assertEqual(resp.status_code, 429)
        self.assertIn("عدد المحاولات", resp.data["detail"])

    def test_one_visitors_ip_limit_does_not_block_other_visitors(self):
        # Everyone reaches Django through the same Next.js server.
        with self._rates(login="2/hour"):
            self.assertEqual(self._login("a", ip="1.1.1.1").status_code, 401)
            self.assertEqual(self._login("b", ip="1.1.1.1").status_code, 401)
            self.assertEqual(self._login("c", ip="1.1.1.1").status_code, 429)
            self.assertEqual(self._login("d", ip="2.2.2.2").status_code, 401)

    def test_forged_earlier_forwarded_entries_do_not_dodge_the_limit(self):
        with self._rates(login="1/hour"):
            self.assertEqual(self._login("a", ip="9.9.9.1, 1.1.1.1").status_code, 401)
            self.assertEqual(self._login("b", ip="9.9.9.2, 1.1.1.1").status_code, 429)

    def test_public_forms_and_registration_are_limited(self):
        payload = {
            "request_type": "شراء", "property_category": "شقق وغرف", "property_type": "شقق وغرف",
            "region": "منطقة الرياض", "city": "الرياض", "district": "الملقا",
            "customer_name": "V", "customer_phone": "0500000013",
        }
        with self._rates(public_requests="1/hour", register="1/hour"):
            self.assertEqual(self.client.post("/api/property-requests/", payload, format="json").status_code, 201)
            self.assertEqual(self.client.post("/api/property-requests/", payload, format="json").status_code, 429)
            account = {"username": "new1", "email": "new1@example.com", "password": "correct-pass-2"}
            self.assertEqual(self.client.post("/api/auth/register/", account, format="json").status_code, 201)
            self.assertEqual(self.client.post("/api/auth/register/", account, format="json").status_code, 429)

    def test_login_still_works_within_the_limits(self):
        resp = self._login(password="correct-pass-1")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("access", resp.data)
