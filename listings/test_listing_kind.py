"""A unit filed under the building it sits in is saved as the unit."""
from django.test import SimpleTestCase

from listings.listing_kind import kind_offered


class KindOfferedTests(SimpleTestCase):
    def test_a_unit_filed_as_a_whole_building_is_the_unit(self):
        self.assertEqual(kind_offered("شقة للإيجار العزيزية ( عزاب )", "عمارة"), "شقة")
        self.assertEqual(kind_offered("شقه عوائل للايجار بحي النرجس", "فيلا"), "شقة")
        self.assertEqual(kind_offered("شقق مفروشة الرياض حي النهضة", "فندق"), "شقة")
        self.assertEqual(kind_offered("غرف عزاب للايجار في اليرموك", "عمارة سكنية"), "غرفة")
        self.assertEqual(kind_offered("استديو بحي طويق شهري 1700", "دور"), "استوديو")

    def test_a_building_stays_a_building(self):
        self.assertEqual(kind_offered("عمارة سكنية للإيجار في العزيزية", "عمارة سكنية"), "عمارة سكنية")
        self.assertEqual(kind_offered("عمارة 12 شقة للبيع", "عمارة"), "عمارة")
        self.assertEqual(kind_offered("فيلا بثلاث وحدات للبيع", "شقة"), "شقة")

    def test_other_disagreements_are_left_to_the_source(self):
        self.assertEqual(kind_offered("مكتب الصدارة للتسويق العقاري شرق الرياض", "أرض سكنية"), "أرض سكنية")
        self.assertEqual(kind_offered("دور للبيع في ضاحية نمار", "فيلا"), "فيلا")
        self.assertEqual(kind_offered("استديو للإيجار حي ظهرة لبن", "شقة"), "شقة")
        self.assertEqual(kind_offered("شقة للبيع", "أرض"), "أرض")

    def test_nothing_to_read_changes_nothing(self):
        self.assertEqual(kind_offered(None, "عمارة"), "عمارة")
        self.assertEqual(kind_offered("شقة للإيجار", ""), "")
