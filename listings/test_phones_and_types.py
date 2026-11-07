from urllib.parse import unquote

from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APITestCase

from listings.management.commands.sync_ads_aqar import AQAR_CATEGORY_MAP, Command as AqarCommand
from listings.models import Customer, Property, PropertyMatch, PropertyRequest
from listings.phones import normalize_phone


class NormalizePhoneTests(SimpleTestCase):
    def test_every_way_of_typing_a_saudi_mobile_gives_one_number(self):
        for typed in ("0512345678", "512345678", "966512345678", "+966512345678", "00966512345678",
                      "051 234 5678", "+966-51-234-5678", "٠٥١٢٣٤٥٦٧٨"):
            self.assertEqual(normalize_phone(typed), "+966512345678", typed)

    def test_other_countries_are_kept(self):
        self.assertEqual(normalize_phone("+201001234567"), "+201001234567")

    def test_what_is_not_a_phone_is_rejected(self):
        # DealApp returns "0" for a hidden number, and account ids used to land here.
        for value in ("0", "", None, "abc", "123", "6a5b0822aaaa1111bbbb2222", "9" * 16):
            self.assertIsNone(normalize_phone(value), value)


class CustomerPhoneTests(TestCase):
    def test_saved_in_one_format_and_empty_when_unusable(self):
        self.assertEqual(Customer.objects.create(name="A", phone="0512345678").phone, "+966512345678")
        self.assertIsNone(Customer.objects.create(name="B", phone="0").phone)
        self.assertIsNone(Customer.objects.create(name="C", phone=None).phone)

    def _match(self, phone):
        customer = Customer.objects.create(name="A", phone=phone, external_id="client-1")
        request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", property_category="x",
            request_type="شراء", city="الرياض", district="الملقا",
        )
        Property.objects.create(
            title="t", external_id="1", city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
        )
        return PropertyMatch.objects.get(request=request_obj)

    def test_whatsapp_link_opens_whatsapp_web_with_international_digits(self):
        link = self._match("0512345678").generate_whatsapp_link()
        self.assertTrue(link.startswith("https://web.whatsapp.com/send?phone=966512345678&text="))

    def test_message_is_the_fixed_template(self):
        message = unquote(self._match("0512345678").generate_whatsapp_link())
        self.assertIn("السلام عليكم ورحمة الله", message)
        self.assertIn("معك تركي الحربي للتسويق العقاري", message)
        self.assertIn("🏠 نوع العقار:", message)
        self.assertIn("💰 السعر:", message)
        self.assertIn("هل ترغب في معرفة المزيد", message)
        self.assertIn("+966590564760", message)
        self.assertNotIn("أستاذ", message)
        self.assertNotIn("غير محدد", message)

    def test_no_whatsapp_link_without_a_number(self):
        self.assertIsNone(self._match(None).generate_whatsapp_link())


class WhatsappLinkAddressTests(CustomerPhoneTests):
    @override_settings(FRONTEND_URL="http://localhost:3001")
    def test_message_has_no_link_when_the_site_runs_on_this_pc(self):
        message = unquote(self._match("0512345678").generate_whatsapp_link())
        self.assertNotIn("localhost", message)
        self.assertNotIn("/properties/", message)
        self.assertIn("هل ترغب", message)

    @override_settings(FRONTEND_URL="https://example.com")
    def test_message_links_to_a_public_site(self):
        self.assertIn("https://example.com/properties/", unquote(self._match("0512345678").generate_whatsapp_link()))


class SameNumberOneCustomerTests(APITestCase):
    def test_public_forms_reuse_the_customer_however_the_number_is_typed(self):
        prop = Property.objects.create(title="t", external_id="1")
        for typed in ("0512345678", "+966 51 234 5678"):
            resp = self.client.post("/api/inquiries/", {
                "property": prop.id, "message": "سؤال", "customer_name": "V", "customer_phone": typed,
            }, format="json")
            self.assertEqual(resp.status_code, 201)
        request_form = {
            "request_type": "شراء", "property_category": "شقق وغرف", "property_type": "شقق وغرف",
            "region": "منطقة الرياض", "city": "الرياض", "district": "الملقا",
            "customer_name": "V", "customer_phone": "966512345678",
        }
        self.assertEqual(self.client.post("/api/property-requests/", request_form, format="json").status_code, 201)
        self.assertEqual(Customer.objects.count(), 1)

    def test_request_form_rejects_a_bad_number(self):
        resp = self.client.post("/api/property-requests/", {
            "request_type": "شراء", "property_category": "شقق وغرف", "property_type": "شقق وغرف",
            "region": "منطقة الرياض", "city": "الرياض", "district": "الملقا",
            "customer_name": "V", "customer_phone": "123",
        }, format="json")
        self.assertEqual(resp.status_code, 400)


class AqarCategoryTests(SimpleTestCase):
    def test_categories_checked_against_real_listings(self):
        expected = {
            2: ("أرض", "للبيع"), 4: ("دور", "للإيجار"), 5: ("فيلا", "للإيجار"), 6: ("شقة", "للبيع"),
            7: ("عمارة", "للبيع"), 8: ("محل", "للإيجار"), 14: ("مكتب", "للإيجار"), 16: ("عمارة", "للإيجار"),
            17: ("مستودع", "للإيجار"), 22: ("دور", "للبيع"), 58: ("استوديو", "للإيجار"),
        }
        for category, (kind, purpose) in expected.items():
            self.assertEqual((AQAR_CATEGORY_MAP[category]["type"], AQAR_CATEGORY_MAP[category]["purpose"]), (kind, purpose))

    def test_mixed_or_unverified_categories_keep_purpose_unknown(self):
        for category in (26, 43, 55):
            self.assertEqual(AqarCommand().get_category_info(category)["purpose"], "غير محدد")
