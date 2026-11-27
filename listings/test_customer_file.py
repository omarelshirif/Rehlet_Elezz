"""The customer is their number: other names are kept beside them, and their page has everything."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from listings.customers import claim_phone, customer_for_phone, merge_customers, note_name
from listings.models import Customer, CustomerName, Inquiry, Property, PropertyMatch, PropertyRequest


def make_request(customer, **fields):
    return PropertyRequest.objects.create(
        customer=customer, property_type="شقة", purpose="شراء", city="الرياض", district="الملقا", **fields,
    )


class NamesOnOneNumberTests(TestCase):
    def test_a_different_name_on_the_same_number_is_kept_beside_the_first(self):
        first = customer_for_phone("+966500000001", "أحمد", "site")
        again = customer_for_phone("+966500000001", "أبو خالد", "staff")
        self.assertEqual(again.pk, first.pk)
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(again.name, "أحمد")
        self.assertEqual(list(first.names.values_list("name", "source")), [("أبو خالد", "staff")])

    def test_the_same_name_again_only_moves_its_last_seen_date(self):
        customer = Customer.objects.create(name="أحمد", phone="0500000001")
        note_name(customer, "أبو خالد", "dealapp")
        CustomerName.objects.update(last_seen_at=timezone.now() - timezone.timedelta(days=3))
        note_name(customer, " أبو خالد ", "site")
        row = customer.names.get()
        self.assertEqual(row.source, "dealapp")
        self.assertGreater(row.last_seen_at, row.first_seen_at - timezone.timedelta(seconds=1))
        self.assertGreater(row.last_seen_at, timezone.now() - timezone.timedelta(minutes=1))

    def test_a_real_name_replaces_a_missing_one_instead_of_being_listed(self):
        customer = Customer.objects.create(name="عميل غير معروف", phone="0500000001")
        note_name(customer, "أحمد", "dealapp")
        note_name(customer, "عميل غير معروف", "dealapp")
        customer.refresh_from_db()
        self.assertEqual(customer.name, "أحمد")
        self.assertFalse(customer.names.exists())

    def test_the_public_and_staff_forms_note_the_name(self):
        Customer.objects.create(name="أحمد", phone="0500000001")
        staff = User.objects.create_user("emp", password="pw12345678", is_staff=True)
        client = APIClient()
        client.force_authenticate(staff)
        response = client.post("/api/employee/requests/", {
            "customer_name": "أحمد العتيبي", "customer_phone": "0500000001", "purpose": "بيع",
            "property_type": "شقة", "city": "الرياض", "district": "الملقا",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(CustomerName.objects.get().name, "أحمد العتيبي")


class MergeTests(TestCase):
    def test_a_pulled_number_that_is_on_file_joins_the_two_customers(self):
        ours = Customer.objects.create(name="أحمد", phone="0500000001")
        ours_request = make_request(ours)
        theirs = Customer.objects.create(name="أبو خالد", external_id="abc", identity="owner")
        their_request = make_request(theirs)
        listing = Property.objects.create(title="فيلا", owner=theirs)

        holder = claim_phone(theirs, "+966500000001", pulled=True)

        self.assertEqual(holder.pk, ours.pk)
        self.assertFalse(Customer.objects.filter(pk=theirs.pk).exists())
        ours.refresh_from_db()
        self.assertEqual((ours.external_id, ours.identity, ours.name), ("abc", "owner", "أحمد"))
        self.assertIsNotNone(ours.phone_pulled_at)
        self.assertEqual(set(ours.requests.values_list("pk", flat=True)), {ours_request.pk, their_request.pk})
        self.assertEqual(Property.objects.get(pk=listing.pk).owner_id, ours.pk)
        self.assertEqual(list(ours.names.values_list("name", "source")), [("أبو خالد", "merge")])

    def test_two_source_customers_with_one_number_are_left_apart(self):
        Customer.objects.create(name="أحمد", phone="0500000001", external_id="one")
        other = Customer.objects.create(name="سعد", external_id="two")
        self.assertIsNone(claim_phone(other, "+966500000001", pulled=True))
        other.refresh_from_db()
        self.assertIsNone(other.phone)
        self.assertEqual(Customer.objects.count(), 2)

    def test_a_free_number_is_simply_saved(self):
        customer = Customer.objects.create(name="سعد", external_id="two")
        self.assertEqual(claim_phone(customer, "+966500000009", pulled=True).pk, customer.pk)
        customer.refresh_from_db()
        self.assertEqual(customer.phone, "+966500000009")
        self.assertIsNotNone(customer.phone_pulled_at)

    def test_merging_carries_the_other_names_and_inquiries(self):
        keep = Customer.objects.create(name="أحمد", phone="0500000001")
        other = Customer.objects.create(name="أحمد", phone="0500000002", email="a@example.com")
        note_name(other, "أبو خالد", "site")
        listing = Property.objects.create(title="فيلا")
        Inquiry.objects.create(customer=other, property=listing)
        merge_customers(keep, other)
        keep.refresh_from_db()
        self.assertEqual(keep.email, "a@example.com")
        self.assertEqual(keep.inquiries.count(), 1)
        self.assertEqual(list(keep.names.values_list("name", flat=True)), ["أبو خالد"])


class CustomerFileApiTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("emp", password="pw12345678", is_staff=True, first_name="منى")
        self.client = APIClient()
        self.client.force_authenticate(self.staff)
        self.customer = Customer.objects.create(name="أحمد", phone="0500000001")

    def _file(self):
        response = self.client.get(f"/api/employee/customers/{self.customer.pk}/")
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_the_file_has_everything_the_customer_did(self):
        note_name(self.customer, "أبو خالد", "dealapp")
        open_request = make_request(self.customer, assigned_to=self.staff, link="https://dealapp.sa/ar/request-details/x")
        make_request(self.customer, is_active=False)
        offered = Property.objects.create(title="فيلا للبيع", owner=self.customer)
        Property.objects.create(title="شقة اشتراها", final_customer=self.customer)
        Inquiry.objects.create(customer=self.customer, property=offered, message="متاح؟")
        sent_at = timezone.now()
        PropertyMatch.objects.create(
            request=open_request, property=Property.objects.create(title="شقة الملقا"), match_score=90,
            is_sent_to_customer=True, sent_at=sent_at, sent_by=self.staff,
        )
        PropertyMatch.objects.create(request=open_request, property=offered, match_score=70)

        data = self._file()

        self.assertEqual(data["phone"], "+966500000001")
        self.assertEqual([row["name"] for row in data["other_names"]], ["أبو خالد"])
        self.assertEqual(data["other_names"][0]["source_label"], "ديل أب")
        self.assertEqual(data["counts"], {
            "requests": 2, "active_requests": 1, "offered_properties": 1, "purchased_properties": 1,
            "inquiries": 1, "sent_matches": 1, "open_matches": 0,
        })
        self.assertEqual([item["id"] for item in data["requests"]][0], open_request.pk)
        self.assertEqual(data["requests"][0]["sent_matches"], 1)
        self.assertEqual(data["requests"][0]["link"], "https://dealapp.sa/ar/request-details/x")
        self.assertEqual(data["offered_properties"][0]["title"], "فيلا للبيع")
        self.assertEqual(data["purchased_properties"][0]["title"], "شقة اشتراها")
        self.assertEqual(data["inquiries"][0]["message"], "متاح؟")
        self.assertEqual(data["sent_matches"][0]["property_title"], "شقة الملقا")
        self.assertEqual(data["sent_matches"][0]["sent_by_name"], "منى")
        self.assertEqual(data["sent_matches"][0]["request"], open_request.pk)
        self.assertEqual(data["staff_names"], ["منى"])
        self.assertIsNotNone(data["last_activity_at"])

    def test_an_empty_customer_still_has_a_file(self):
        data = self._file()
        self.assertEqual(data["requests"], [])
        self.assertEqual(data["counts"]["requests"], 0)
        self.assertEqual(data["staff_names"], [])

    def test_only_staff_may_read_it(self):
        self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
        self.assertEqual(self.client.get(f"/api/employee/customers/{self.customer.pk}/").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(f"/api/employee/customers/{self.customer.pk}/").status_code, 401)

    def test_renaming_keeps_the_old_name_on_the_page(self):
        response = self.client.patch(
            f"/api/employee/customers/{self.customer.pk}/", {"name": "أحمد العتيبي"}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(self.customer.names.values_list("name", "source")), [("أحمد", "renamed")])
        # Going back to it takes it off the list of other names.
        self.client.patch(f"/api/employee/customers/{self.customer.pk}/", {"name": "أحمد"}, format="json")
        self.assertEqual(list(self.customer.names.values_list("name", flat=True)), ["أحمد العتيبي"])

    def test_the_list_finds_a_customer_by_an_older_name(self):
        note_name(self.customer, "أبو خالد", "dealapp")
        Customer.objects.create(name="سعد", phone="0500000002")
        response = self.client.get("/api/employee/customers/", {"q": "خالد"})
        self.assertEqual([row["id"] for row in response.data["results"]], [self.customer.pk])

    def test_the_list_filters_by_what_the_customer_is_and_has(self):
        broker = Customer.objects.create(name="وسيط", external_id="abc", identity="broker")
        haraj = Customer.objects.create(name="حراج", external_id="haraj-9", phone="0500000003", identity="seeker")
        make_request(haraj)
        make_request(haraj)

        def ids(query):
            return {row["id"] for row in self.client.get(f"/api/employee/customers/?{query}").data["results"]}

        self.assertEqual(ids("identity=broker"), {broker.pk})
        self.assertEqual(ids("identity=none"), {self.customer.pk})
        self.assertEqual(ids("source=haraj"), {haraj.pk})
        self.assertEqual(ids("source=direct,dealapp"), {self.customer.pk, broker.pk})
        self.assertEqual(ids("phone=no"), {broker.pk})
        self.assertEqual(ids("phone=yes&count_min=2"), {haraj.pk})
        self.assertEqual(ids("count_max=0"), {self.customer.pk, broker.pk})

        options = self.client.get("/api/employee/customers/?identity=broker").data["filter_options"]
        self.assertEqual(options["phones"], [{"value": "yes", "count": 2}, {"value": "no", "count": 1}])
        self.assertEqual(
            sorted((row["value"], row["count"]) for row in options["sources"]),
            [("dealapp", 1), ("direct", 1), ("haraj", 1)],
        )
        self.assertIn({"value": "none", "count": 1}, options["identities"])

    def test_inquiries_say_which_customer_they_are_from(self):
        listing = Property.objects.create(title="فيلا")
        Inquiry.objects.create(customer=self.customer, property=listing)
        response = self.client.get("/api/employee/inquiries/")
        self.assertEqual(response.data["results"][0]["customer"], self.customer.pk)
