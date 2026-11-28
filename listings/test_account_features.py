from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from listings.models import Customer, Favorite, Inquiry, Property, PropertyMatch, PropertyRequest

STRONG_PASSWORD = 'Rehlet-Elezz-2026!'


class AccountCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('someone', password=STRONG_PASSWORD)
        self.other = User.objects.create_user('another', password=STRONG_PASSWORD)
        self.client.force_authenticate(self.user)
        self.listing = Property.objects.create(
            title='شقة', external_id='1', city='الرياض', district='الملقا',
            purpose='للبيع', property_type='شقة', advertiser_name='مالك سري', advertiser_phone='0500000001',
            image_count=1,  # the site, and a visitor's own matches, show listings that have photos
        )

    def _request_payload(self, **overrides):
        payload = {
            'request_type': 'شراء', 'property_category': 'شقة', 'property_type': 'شقة',
            'region': 'منطقة الرياض', 'city': 'الرياض', 'district': 'الملقا',
            'customer_name': 'عميل', 'customer_phone': '0512345678',
        }
        payload.update(overrides)
        return payload


class SignedOutTests(AccountCase):
    def test_every_account_endpoint_needs_a_login(self):
        self.client.force_authenticate(None)
        for path in ('me/', 'me/favorites/', 'me/favorites/ids/', 'me/requests/', 'me/inquiries/', 'me/password/'):
            self.assertEqual(self.client.get(f'/api/{path}').status_code, 401, path)


class FavoriteTests(AccountCase):
    def test_add_list_and_remove(self):
        self.assertEqual(self.client.post('/api/me/favorites/', {'property': self.listing.id}).status_code, 201)
        self.assertEqual(self.client.post('/api/me/favorites/', {'property': self.listing.id}).status_code, 201)
        self.assertEqual(Favorite.objects.count(), 1)
        self.assertEqual(self.client.get('/api/me/favorites/ids/').data['ids'], [self.listing.id])
        results = self.client.get('/api/me/favorites/').data['results']
        self.assertEqual([row['id'] for row in results], [self.listing.id])
        self.assertNotIn('advertiser_phone', results[0])
        self.assertEqual(self.client.delete(f'/api/me/favorites/{self.listing.id}/').status_code, 204)
        self.assertEqual(self.client.get('/api/me/favorites/').data['count'], 0)

    def test_other_users_favorites_stay_private(self):
        Favorite.objects.create(user=self.other, property=self.listing)
        self.assertEqual(self.client.get('/api/me/favorites/').data['count'], 0)
        self.client.delete(f'/api/me/favorites/{self.listing.id}/')
        self.assertEqual(Favorite.objects.count(), 1)

    def test_an_ended_listing_stays_marked_as_ended_and_cannot_be_added(self):
        Favorite.objects.create(user=self.user, property=self.listing)
        Property.objects.filter(id=self.listing.id).update(is_active=False)
        rows = self.client.get('/api/me/favorites/').data['results']
        self.assertEqual([(row['id'], row['is_active']) for row in rows], [(self.listing.id, False)])
        self.assertEqual(self.client.post('/api/me/favorites/', {'property': self.listing.id}).status_code, 400)


class MyRequestTests(AccountCase):
    def _create(self):
        self.assertEqual(self.client.post('/api/me/requests/', self._request_payload()).status_code, 201)
        return PropertyRequest.objects.get(submitted_by=self.user)

    def test_request_is_listed_with_its_good_matches(self):
        request_obj = self._create()
        rows = self.client.get('/api/me/requests/').data['results']
        self.assertEqual(rows[0]['id'], request_obj.id)
        self.assertEqual(rows[0]['match_count'], 1)
        results = self.client.get(f'/api/me/requests/{request_obj.id}/matches/').data['results']
        self.assertEqual([row['id'] for row in results], [self.listing.id])
        self.assertNotIn('advertiser_name', results[0])

    def test_weak_and_ended_matches_are_not_shown(self):
        request_obj = self._create()
        match = PropertyMatch.objects.get(request=request_obj)
        PropertyMatch.objects.filter(id=match.id).update(match_score=40, is_handled=True)
        self.assertEqual(self.client.get(f'/api/me/requests/{request_obj.id}/matches/').data['count'], 0)
        self.assertEqual(self.client.get('/api/me/requests/').data['results'][0]['match_count'], 0)
        PropertyMatch.objects.filter(id=match.id).update(match_score=90)
        Property.objects.filter(id=self.listing.id).update(is_active=False)
        self.assertEqual(self.client.get(f'/api/me/requests/{request_obj.id}/matches/').data['count'], 0)
        self.assertEqual(self.client.get('/api/me/requests/').data['results'][0]['match_count'], 0)

    def test_another_users_request_is_not_found(self):
        request_obj = self._create()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/me/requests/').data['count'], 0)
        for method, path in (
            ('get', f'/api/me/requests/{request_obj.id}/'),
            ('get', f'/api/me/requests/{request_obj.id}/matches/'),
            ('delete', f'/api/me/requests/{request_obj.id}/'),
        ):
            self.assertEqual(getattr(self.client, method)(path).status_code, 404, path)

    def test_typing_someones_phone_does_not_reveal_or_claim_their_requests(self):
        victim = Customer.objects.create(name='اسم شخص آخر', phone='0512345678')
        theirs = PropertyRequest.objects.create(customer=victim, purpose='للبيع', property_type='شقة', city='الرياض', district='الملقا')
        self._create()
        ids = [row['id'] for row in self.client.get('/api/me/requests/').data['results']]
        self.assertNotIn(theirs.id, ids)
        self.assertEqual(len(ids), 1)
        me = self.client.get('/api/me/')
        self.assertEqual(me.data['name'], 'عميل')
        self.assertNotIn('اسم شخص آخر', str(self.client.get('/api/me/requests/').data))

    def test_cancelling_keeps_the_lead_for_the_agency(self):
        request_obj = self._create()
        self.assertEqual(self.client.delete(f'/api/me/requests/{request_obj.id}/').status_code, 204)
        request_obj.refresh_from_db()
        self.assertTrue(request_obj.hidden_by_staff)
        self.assertFalse(request_obj.is_active)
        self.assertEqual(self.client.get('/api/me/requests/').data['count'], 0)

    def test_public_form_stays_anonymous(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post('/api/property-requests/', self._request_payload()).status_code, 201)
        self.assertIsNone(PropertyRequest.objects.get().submitted_by)

    def test_forms_are_prefilled_from_what_the_user_typed(self):
        self.assertEqual(self.client.get('/api/me/').data, {'username': 'someone', 'name': '', 'phone': ''})
        self._create()
        self.assertEqual(self.client.get('/api/me/').data, {'username': 'someone', 'name': 'عميل', 'phone': '+966512345678'})


class MyInquiryTests(AccountCase):
    def test_inquiry_is_listed_with_its_status(self):
        payload = {'property': self.listing.id, 'message': 'مهتم', 'customer_name': 'عميل', 'customer_phone': '0512345678'}
        self.assertEqual(self.client.post('/api/me/inquiries/', payload).status_code, 201)
        Inquiry.objects.update(status='contacted')
        row = self.client.get('/api/me/inquiries/').data['results'][0]
        self.assertEqual(row['status_label'], 'تم التواصل')
        self.assertEqual(row['property_title'], 'شقة')
        self.assertTrue(row['property_active'])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/me/inquiries/').data['count'], 0)


class PrefillTests(AccountCase):
    def test_phone_comes_from_the_newest_form_of_either_kind(self):
        payload = {'property': self.listing.id, 'message': 'مهتم', 'customer_name': 'عميل', 'customer_phone': '0512345678'}
        self.client.post('/api/me/inquiries/', payload)
        self.assertEqual(self.client.get('/api/me/').data['phone'], '+966512345678')
        self.client.post('/api/me/requests/', self._request_payload(customer_phone='0512345679'))
        self.assertEqual(self.client.get('/api/me/').data['phone'], '+966512345679')


class PasswordChangeTests(AccountCase):
    def _change(self, current, new):
        return self.client.post('/api/me/password/', {'current_password': current, 'new_password': new})

    def test_wrong_current_password_is_refused(self):
        resp = self._change('wrong', 'Another-Strong-2026!')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('current_password', resp.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(STRONG_PASSWORD))

    def test_weak_new_password_is_refused_in_arabic(self):
        resp = self._change(STRONG_PASSWORD, '123')
        self.assertEqual(resp.status_code, 400)
        self.assertRegex(resp.data['new_password'][0], '[؀-ۿ]')

    def test_change_signs_out_every_session(self):
        refresh = str(RefreshToken.for_user(self.user))
        self.assertEqual(self._change(STRONG_PASSWORD, 'Another-Strong-2026!').status_code, 204)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Another-Strong-2026!'))
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post('/api/auth/refresh/', {'refresh': refresh}).status_code, 401)


class AccountListFilterTests(AccountCase):
    """A visitor's own lists take the same kind of filters as the public list."""

    def test_saved_listings_filter_and_count_only_their_own(self):
        villa = Property.objects.create(
            title='فيلا', external_id='2', city='الرياض', district='النرجس', purpose='للإيجار', property_type='فيلا',
        )
        Favorite.objects.create(user=self.user, property=self.listing)
        Favorite.objects.create(user=self.user, property=villa)
        Favorite.objects.create(user=self.other, property=villa)

        data = self.client.get('/api/me/favorites/?property_type=فيلا').data
        self.assertEqual([row['id'] for row in data['results']], [villa.id])
        self.assertEqual(
            data['filter_options']['types'], [{'value': 'شقة', 'count': 1}, {'value': 'فيلا', 'count': 1}],
        )

    def test_requests_filter_by_type_and_district(self):
        self.client.post('/api/me/requests/', self._request_payload(), format='json')
        self.client.post(
            '/api/me/requests/',
            self._request_payload(request_type='إيجار', property_type='فيلا', property_category='فيلا', district='النرجس'),
            format='json',
        )
        data = self.client.get('/api/me/requests/?district=النرجس').data
        self.assertEqual([row['property_type'] for row in data['results']], ['فيلا'])
        self.assertEqual(self.client.get('/api/me/requests/?type=شراء').data['count'], 1)
        self.assertEqual(sorted(data['filter_options']), ['categories', 'districts', 'types'])
        self.assertEqual(len(data['filter_options']['districts']), 2)
        # A staff-only filter in the address changes nothing for a visitor.
        self.assertEqual(self.client.get('/api/me/requests/?serious=yes').data['count'], 2)

    def test_inquiries_filter_by_status(self):
        Inquiry.objects.create(customer=Customer.objects.create(name='x', phone='0512345671'),
                               property=self.listing, submitted_by=self.user, status='new')
        Inquiry.objects.create(customer=Customer.objects.create(name='y', phone='0512345672'),
                               property=self.listing, submitted_by=self.user, status='contacted')
        data = self.client.get('/api/me/inquiries/?status=contacted').data
        self.assertEqual(data['count'], 1)
        self.assertEqual(
            sorted((row['value'], row['label'], row['count']) for row in data['filter_options']['statuses']),
            [('contacted', 'تم التواصل', 1), ('new', 'جديد', 1)],
        )

    def test_a_requests_matches_filter_like_any_list_of_listings(self):
        self.client.post('/api/me/requests/', self._request_payload(), format='json')
        mine = PropertyRequest.objects.get(submitted_by=self.user)
        other = Property.objects.create(
            title='شقة 2', external_id='3', city='الرياض', district='الملقا', purpose='للبيع',
            property_type='شقة', price_display='900,000', image_count=1,
        )
        PropertyMatch.objects.update_or_create(request=mine, property=self.listing, defaults={'match_score': 90})
        PropertyMatch.objects.update_or_create(request=mine, property=other, defaults={'match_score': 90})
        url = f'/api/me/requests/{mine.id}/matches/'
        self.assertEqual(self.client.get(url).data['count'], 2)
        data = self.client.get(f'{url}?min_price=500000').data
        self.assertEqual([row['id'] for row in data['results']], [other.id])
        self.assertEqual(data['filter_options']['types'], [{'value': 'شقة', 'count': 2}])
