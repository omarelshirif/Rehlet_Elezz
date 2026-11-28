import io
import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase
from rest_framework import status

from listings.models import Customer, Property, PropertyMatch, PropertyRequest


def make_property(**kwargs):
    defaults = dict(
        title='شقة للبيع',
        purpose='شراء',
        property_type='شقة',
        city='جدة',
        district='الشاطئ',
        price_display='500,000',
        is_agency_property=True,
        image_count=1,  # matches only show for listings with photos
    )
    defaults.update(kwargs)
    return Property.objects.create(**defaults)


class PropertyListAPITests(APITestCase):
    def setUp(self):
        make_property(is_agency_property=True, title='عقار الوكالة')
        make_property(is_agency_property=False, title='عقار عميل', price_display='800,000')
        make_property(is_agency_property=False, title='عقار عميل بدون سعر', price_display='')

    def test_default_source_is_agency(self):
        resp = self.client.get('/api/properties/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['count'], 1)

    def test_source_customers(self):
        resp = self.client.get('/api/properties/?source=customers')
        self.assertEqual(resp.data['count'], 2)

    def test_price_range_filter_does_not_500_on_blank_price(self):
        resp = self.client.get('/api/properties/?source=customers&min_price=100000&max_price=900000')
        self.assertEqual(resp.status_code, 200)
        titles = [r['title'] for r in resp.data['results']]
        self.assertIn('عقار عميل', titles)
        self.assertNotIn('عقار عميل بدون سعر', titles)

    def test_purpose_filter_uses_real_field_name(self):
        make_property(purpose='إيجار', title='عقار للإيجار', is_agency_property=True)
        resp = self.client.get('/api/properties/?source=agency&purpose=إيجار')
        self.assertEqual(resp.data['count'], 1)
        self.assertEqual(resp.data['results'][0]['title'], 'عقار للإيجار')

    def test_detail_endpoint(self):
        prop = Property.objects.first()
        resp = self.client.get(f'/api/properties/{prop.id}/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('images', resp.data)


class PropertyRequestPublicAPITests(APITestCase):
    def test_create_property_request_gets_or_creates_customer(self):
        payload = {
            'request_type': 'شراء',
            'property_category': 'شقق وغرف',
            'property_type': 'شقة',
            'region': 'منطقة مكة المكرمة',
            'city': 'جدة',
            'district': 'الشاطئ',
            'min_price': 100000,
            'max_price': 500000,
            'customer_name': 'Test Customer',
            'customer_phone': '0511111111',
        }
        resp = self.client.post('/api/property-requests/', payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Customer.objects.filter(phone='+966511111111').count(), 1)
        self.assertEqual(PropertyRequest.objects.filter(customer__phone='+966511111111').count(), 1)

        # another request from the same phone should not create a duplicate customer
        payload.update(customer_name='Different Name', district='الروضة')
        resp2 = self.client.post('/api/property-requests/', payload, format='json')
        self.assertEqual(resp2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Customer.objects.filter(phone='+966511111111').count(), 1)


class AuthAPITests(APITestCase):
    def test_register_returns_tokens(self):
        resp = self.client.post('/api/auth/register/', {
            'username': 'newuser', 'email': 'newuser@example.com', 'password': 'strongpass123',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIn('access', resp.data)
        self.assertIn('refresh', resp.data)
        self.assertEqual(resp.data['is_staff'], False)

    def test_register_duplicate_email_rejected(self):
        User.objects.create_user(username='existing', email='dupe@example.com', password='x')
        resp = self.client.post('/api/auth/register/', {
            'username': 'another', 'email': 'dupe@example.com', 'password': 'strongpass123',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_returns_is_staff_flag(self):
        User.objects.create_user(username='staffer', password='pw12345678', is_staff=True)
        resp = self.client.post('/api/auth/login/', {'username': 'staffer', 'password': 'pw12345678'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['is_staff'])

    def test_login_bad_credentials(self):
        resp = self.client.post('/api/auth/login/', {'username': 'nope', 'password': 'nope'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


class EmployeeEndpointPermissionTests(APITestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # ImageField uploads in tests hit real disk storage (Django doesn't swap this
        # automatically like it does the DB) — redirect MEDIA_ROOT to a throwaway temp
        # dir so test uploads never land in the real media/ directory.
        cls._media_root = tempfile.mkdtemp()
        cls._override = override_settings(MEDIA_ROOT=cls._media_root)
        cls._override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._override.disable()
        shutil.rmtree(cls._media_root, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.staff = User.objects.create_user(username='staff1', password='pw12345678', is_staff=True)
        self.regular = User.objects.create_user(username='regular1', password='pw12345678', is_staff=False)

    def _token_for(self, username, password):
        resp = self.client.post('/api/auth/login/', {'username': username, 'password': password}, format='json')
        return resp.data['access']

    def test_dashboard_requires_auth(self):
        resp = self.client.get('/api/employee/dashboard/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_dashboard_rejects_non_staff(self):
        token = self._token_for('regular1', 'pw12345678')
        resp = self.client.get('/api/employee/dashboard/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_dashboard_allows_staff(self):
        make_property(is_agency_property=True)
        token = self._token_for('staff1', 'pw12345678')
        resp = self.client.get('/api/employee/dashboard/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('total_customers_count', resp.data)

    def test_add_request_parses_arabic_purpose(self):
        token = self._token_for('staff1', 'pw12345678')
        payload = {
            'customer_name': 'Buyer', 'customer_phone': '0522222222',
            'purpose': 'بيع', 'property_type': 'شقة', 'city': 'الرياض', 'district': 'النرجس',
        }
        resp = self.client.post('/api/employee/requests/', payload, format='json',
                                 HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        req = PropertyRequest.objects.get(customer__phone='+966522222222')
        self.assertEqual(req.purpose, 'شراء')
        self.assertEqual(req.request_type, 'شراء')

        # anything without 'بيع' in it should parse as rent
        payload['customer_phone'] = '0533333333'
        payload['purpose'] = 'إيجار'
        resp2 = self.client.post('/api/employee/requests/', payload, format='json',
                                  HTTP_AUTHORIZATION=f'Bearer {token}')
        req2 = PropertyRequest.objects.get(customer__phone='+966533333333')
        self.assertEqual(req2.purpose, 'إيجار')

    def test_add_property_with_images(self):
        token = self._token_for('staff1', 'pw12345678')
        buffer = io.BytesIO()
        Image.new('RGB', (1, 1)).save(buffer, format='PNG')
        image = SimpleUploadedFile('test.png', buffer.getvalue(), content_type='image/png')
        resp = self.client.post('/api/employee/properties/', {
            'title': 'عقار جديد', 'city': 'جدة', 'is_agency_property': 'true', 'images': [image],
        }, format='multipart', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(resp.data['images']), 1)

    def test_sync_rejects_unknown_task_type(self):
        token = self._token_for('staff1', 'pw12345678')
        resp = self.client.post('/api/employee/sync/bogus/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_sync_requires_staff(self):
        token = self._token_for('regular1', 'pw12345678')
        resp = self.client.post('/api/employee/sync/ads/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


class SmartMatchesAPITests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username='staff2', password='pw12345678', is_staff=True)
        customer = Customer.objects.create(name='Buyer', phone='0544444444')
        self.request_obj = PropertyRequest.objects.create(
            customer=customer, request_type='شراء', purpose='شراء',
            property_category='شقق وغرف', property_type='شقة',
            city='جدة', district='الشاطئ',
        )
        self.prop = make_property(city='جدة', district='الشاطئ', purpose='شراء', property_type='شقة')

    def _staff_token(self):
        resp = self.client.post('/api/auth/login/', {'username': 'staff2', 'password': 'pw12345678'}, format='json')
        return resp.data['access']

    def test_matching_signal_creates_match_on_property_save(self):
        # the post_save signal (listings/signals.py -> listings/matcher.py) should have
        # already created a match when make_property() ran in setUp
        self.assertTrue(PropertyMatch.objects.filter(request=self.request_obj, property=self.prop).exists())

    def test_whatsapp_link_points_at_frontend_url(self):
        match = PropertyMatch.objects.get(request=self.request_obj, property=self.prop)
        link = match.generate_whatsapp_link()
        self.assertNotIn('127.0.0.1:8000', link)

    def test_request_matches_endpoint(self):
        token = self._staff_token()
        resp = self.client.get(f'/api/employee/requests/{self.request_obj.id}/matches/',
                                HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(resp.data['matches']), 1)
        self.assertIn('whatsapp_link', resp.data['matches'][0])

    def test_smart_matches_list_endpoint(self):
        token = self._staff_token()
        resp = self.client.get('/api/employee/matches/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(resp.data['total_matches_found'], 1)
