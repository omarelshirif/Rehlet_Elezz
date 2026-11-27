"""A Haraj request is what its title asks for, not the section it was filed under."""
from django.test import SimpleTestCase

from listings.haraj import requested_kind


def post(title, tag="شقق للايجار"):
    return {"title": title, "tags": [tag] if tag else []}


class RequestedKindTests(SimpleTestCase):
    def test_the_title_wins_when_it_names_another_kind_than_the_section(self):
        self.assertEqual(requested_kind(post("مطلوب عماره قديم الرياض")), ("عمارة", "للإيجار"))
        self.assertEqual(requested_kind(post("مطلوب للاستثمار شقه", "فلل للبيع")), ("شقة", "للبيع"))
        self.assertEqual(requested_kind(post("مطلوب غرفه تكفي شخصين فيها مطبخ")), ("غرفة", "للإيجار"))
        self.assertEqual(requested_kind(post("مطلوب محل في العليا.")), ("محل", "للإيجار"))
        self.assertEqual(requested_kind(post("مطلوب استديو او غرفه وصاله لشخص واحد")), ("استوديو", "للإيجار"))

    def test_the_section_stays_when_the_title_agrees_or_names_nothing(self):
        self.assertEqual(requested_kind(post("مطلوب شقة عوائل")), ("شقة", "للإيجار"))
        self.assertEqual(requested_kind(post("مطلوب سكن قريب من الجامعة")), ("شقة", "للإيجار"))
        # Either would do, so the one the poster filed it under stands.
        self.assertEqual(requested_kind(post("مطلوب دور ارضي او شقه 4 غرف للايجار")), ("شقة", "للإيجار"))
        self.assertEqual(
            requested_kind(post("مطلوب شاليه او استراحه فخم ايجار سنوي", "استراحات للايجار")), ("استراحة", "للإيجار"),
        )

    def test_a_number_of_rooms_is_not_a_request_for_a_room(self):
        self.assertEqual(requested_kind(post("مطلوب 3 غرف وصاله للايجار")), ("شقة", "للإيجار"))
        self.assertEqual(requested_kind(post("مطلوب فيلا 5 غرف", "شقق للبيع")), ("فيلا", "للبيع"))

    def test_a_purpose_the_title_states_wins_over_the_section(self):
        self.assertEqual(requested_kind(post("مطلوب شقة للبيع")), ("شقة", "للبيع"))
        self.assertEqual(requested_kind(post("مطلوب شراء عماره في الشفاء")), ("عمارة", "للبيع"))
        self.assertEqual(requested_kind(post("مطلوب للشقه ايجار", "شقق للبيع")), ("شقة", "للإيجار"))
        # Both said: the title doesn't settle it.
        self.assertEqual(requested_kind(post("مطلوب شقة ايجار او شراء")), ("شقة", "للإيجار"))

    def test_without_a_section_the_title_must_say_both(self):
        self.assertEqual(requested_kind(post("مطلوب شقة للايجار", None)), ("شقة", "للإيجار"))
        self.assertIsNone(requested_kind(post("مطلوب عماره قديم", None)))
