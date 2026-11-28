from datetime import datetime, timedelta, timezone as tz

from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from listings.management.commands.sync_requests import request_details
from listings.matcher import MIN_VISIBLE_SCORE, match_fits, requeue_aged_listings, score_match
from listings.models import Customer, Property, PropertyMatch, PropertyRequest
from listings.request_wishes import wishes_from_note

NOW = datetime(2026, 11, 26, tzinfo=tz.utc)


def request(**fields):
    return {
        "id": 1, "city": "الرياض", "purpose": "للبيع", "district": "العارض", "property_type": "فيلا",
        "min_price": None, "max_price": None, "area": "", "min_rooms": None, "min_bathrooms": None,
        "min_livings": None, "prefers_new": None, **fields,
    }


def listing(days_old=1, **fields):
    return {
        "id": 2, "city": "الرياض", "purpose": "للبيع", "district": "العارض", "property_type": "فيلا",
        "price_display": "0", "area": None, "rent_period": "", "rooms": None, "bathrooms": None,
        "livings": None, "age": None, "listed_at": NOW - timedelta(days=days_old), "created_at": NOW, **fields,
    }


class NextScoreTests(SimpleTestCase):
    def score(self, wanted, offered):
        return score_match(wanted, offered, NOW)

    def test_everything_known_and_fitting_is_a_hundred(self):
        wanted = request(max_price=2_000_000, area="600 م²", min_rooms=5, min_bathrooms=4, min_livings=2)
        offered = listing(price_display="1,900,000", area=600, rooms=5, bathrooms=4, livings=2)
        self.assertEqual(self.score(wanted, offered), 100)

    def test_what_nobody_said_is_left_out_instead_of_guessed(self):
        fits = match_fits(request(area="600 م²"), listing(area=600, rooms=7))
        self.assertEqual({part for part, fit in fits.items() if fit is not None}, {"area"})
        self.assertEqual(self.score(request(area="600 م²"), listing(area=600, rooms=7)), 100)

    def test_far_over_budget_is_hidden_whatever_else_fits(self):
        wanted = request(max_price=1_000_000, area="600 م²", min_rooms=5)
        self.assertLess(self.score(wanted, listing(price_display="1,200,000", area=600, rooms=5)), MIN_VISIBLE_SCORE)
        self.assertGreaterEqual(self.score(wanted, listing(price_display="1,050,000", area=600, rooms=5)), MIN_VISIBLE_SCORE)

    def test_fewer_rooms_than_wanted_costs_more_than_extra_ones(self):
        wanted = request(min_rooms=5)
        fit = lambda rooms: match_fits(wanted, listing(rooms=rooms))["rooms"]
        self.assertEqual([fit(5), fit(6), fit(4), fit(3)], [1, 1, 0.5, 0])
        self.assertLess(fit(9), 1)

    def test_a_newer_listing_scores_higher(self):
        wanted = request(area="600 م²")
        scores = [self.score(wanted, listing(days_old=days, area=600)) for days in (3, 20, 45, 100, 300)]
        # It fits all that was asked, so newness moves it within the top ten points only.
        self.assertEqual(scores, [100, 98, 95, 92, 90])

    def test_each_request_is_weighed_by_what_it_asks_for(self):
        villa = dict(price_display="2,000,000", area=300, rooms=5)
        # Only an area was asked for, and it is half off: that is the whole score.
        self.assertEqual(self.score(request(area="600 م²"), listing(**villa)), 10)
        # The same listing for a customer who also named a budget it fits and rooms it has:
        # 74 of what was asked for, placed among the listings inside the budget (80 to 100).
        asked_more = request(area="600 م²", max_price=2_000_000, min_rooms=5)
        self.assertEqual(self.score(asked_more, listing(**villa)), 87)

    def test_how_new_a_listing_is_orders_them_but_hides_none_by_itself(self):
        # Nothing to compare: every listing stays, newest on top, and under the ones that were
        # measured and fit.
        scores = [self.score(request(), listing(days_old=days)) for days in (3, 45, 300)]
        self.assertEqual(scores, [75, 68, 60])
        # A budget was named and the listing has no price: still newest first, among the
        # listings whose price is unknown (60 to 69).
        budgeted = [self.score(request(max_price=2_000_000), listing(days_old=days)) for days in (3, 45, 300)]
        self.assertEqual(budgeted, [69, 65, 60])

    def test_a_listing_with_no_price_stays_under_the_priced_ones_for_a_customer_with_a_budget(self):
        wanted = request(max_price=2_000_000, area="600 م²")
        self.assertEqual(self.score(wanted, listing(price_display="1,900,000", area=600)), 100)
        self.assertEqual(self.score(wanted, listing(area=600)), 69)
        # No budget was named, so the missing price takes nothing away.
        self.assertEqual(self.score(request(area="600 م²"), listing(area=600)), 100)
        # It fits what was asked for and is a year old: still shown.
        wanted = request(max_price=2_000_000, area="600 م²")
        self.assertGreaterEqual(self.score(wanted, listing(days_old=365, price_display="2,000,000", area=420)), MIN_VISIBLE_SCORE)

    def test_a_tiny_purchase_budget_is_a_price_per_metre(self):
        wanted = request(min_price=2000, max_price=2000, property_type="أرض")
        fit = lambda price: match_fits(wanted, listing(price_display=price, area=500, property_type="أرض"))["price"]
        self.assertEqual(fit("1,000,000"), 1)   # 2,000 a metre
        self.assertEqual(fit("1,500,000"), 0)   # 3,000 a metre
        self.assertIsNone(match_fits(wanted, listing(price_display="1,000,000"))["price"])

    def test_a_rent_budget_too_small_to_mean_anything_is_not_compared(self):
        wanted = request(purpose="للإيجار", min_price=45, max_price=45)
        self.assertIsNone(match_fits(wanted, listing(purpose="للإيجار", price_display="40,000"))["price"])

    def test_area_takes_half_again_to_stop_counting(self):
        fit = lambda area: match_fits(request(area="600 م²"), listing(area=area))["area"]
        self.assertEqual([fit(600), fit(750), fit(900)], [1, 0.5, 0])

    def test_a_customer_who_prefers_new_gets_newer_buildings_first(self):
        wanted = request(prefers_new=True)
        fit = lambda age: match_fits(wanted, listing(age=age))["age"]
        self.assertEqual(fit("جديد"), 1)
        self.assertGreater(fit("2 سنوات"), fit("10 سنوات"))
        self.assertIsNone(fit(None))
        self.assertIsNone(match_fits(request(), listing(age="جديد"))["age"])


class NoteWishesTests(SimpleTestCase):
    def test_counts_written_plainly_are_read(self):
        self.assertEqual(wishes_from_note("مطلوب فيلا 5 غرف و3 صالات و4 دورات مياه"), {"min_rooms": 5, "min_livings": 3, "min_bathrooms": 4})
        self.assertEqual(wishes_from_note("شقة غرفتين وصالة وحمامين"), {"min_rooms": 2, "min_livings": 1, "min_bathrooms": 2})
        self.assertEqual(wishes_from_note("ثلاث غرف نوم"), {"min_rooms": 3})
        self.assertEqual(wishes_from_note("٤ غرف"), {"min_rooms": 4})
        self.assertEqual(wishes_from_note("غرفة وصالة"), {"min_rooms": 1, "min_livings": 1})

    def test_unclear_notes_give_nothing(self):
        self.assertEqual(wishes_from_note("شارع 20 وأعلى"), {})
        self.assertEqual(wishes_from_note("فيلا مع غرفة سائق"), {})
        self.assertEqual(wishes_from_note(""), {})
        self.assertEqual(wishes_from_note(None), {})


class RequestDetailsTests(SimpleTestCase):
    def test_the_note_and_the_new_property_wish_come_with_the_request(self):
        details = request_details({"note": " شارع 20 ", "relatedQuestions": {"preferredNewProperty": True}})
        self.assertEqual((details["customer_note"], details["prefers_new"]), ("شارع 20", True))

    def test_what_dealapp_did_not_send_is_left_alone(self):
        self.assertEqual(request_details({"relatedQuestions": {"area": 600}}), {})


class StoredScoresTests(TestCase):
    def setUp(self):
        self.request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="سعد"), purpose="للبيع", property_type="فيلا",
            city="الرياض", district="العارض", area="600 م²",
        )
        self.listing = Property.objects.create(
            title="فيلا", external_id="v1", city="الرياض", purpose="للبيع", property_type="فيلا",
            district="العارض", price_display="2,000,000", area=600, rooms=5,
        )
        self.match = PropertyMatch.objects.get(request=self.request_obj, property=self.listing)

    def test_rescoring_changes_the_score_and_keeps_the_marks(self):
        PropertyMatch.objects.filter(pk=self.match.pk).update(match_score=41, is_handled=True, is_sent_to_customer=True)
        call_command("rescore_matches", stdout=StringIO())
        self.match.refresh_from_db()
        self.assertEqual(self.match.match_score, 100)
        self.assertTrue(self.match.is_handled and self.match.is_sent_to_customer)

    def test_staff_filling_in_rooms_rescores_the_request(self):
        self.request_obj.min_rooms = 7
        self.request_obj.save(update_fields=["min_rooms"])
        self.request_obj.refresh_from_db()
        self.assertIsNone(self.request_obj.matched_at)

    def test_a_listing_that_passed_a_newness_step_is_scored_again(self):
        now = timezone.now()
        listed = now - timedelta(days=20)
        Property.objects.filter(pk=self.listing.pk).update(listed_at=listed, matched_at=now - timedelta(days=10))
        requeue_aged_listings(now)
        self.listing.refresh_from_db()
        self.assertIsNone(self.listing.matched_at)
        # Scored since it passed the step: left alone.
        Property.objects.filter(pk=self.listing.pk).update(matched_at=now - timedelta(days=1))
        requeue_aged_listings(now)
        self.listing.refresh_from_db()
        self.assertIsNotNone(self.listing.matched_at)
