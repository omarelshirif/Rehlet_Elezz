import io
import shutil
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from listings.api import serializers as api_serializers
from listings.models import Property


class RegisterPasswordTests(APITestCase):
    def setUp(self):
        cache.clear()

    def _register(self, password, username="new_person"):
        return self.client.post("/api/auth/register/", {
            "username": username, "email": "new_person@example.com", "password": password,
        }, format="json")

    def test_weak_passwords_are_refused_with_an_arabic_reason(self):
        for password in ("short1", "12345678901", "password123", "new_person1"):
            resp = self._register(password)
            self.assertEqual(resp.status_code, 400, password)
            self.assertRegex(resp.data["password"][0], "[؀-ۿ]")
        self.assertFalse(User.objects.filter(username="new_person").exists())

    def test_strong_password_is_accepted(self):
        self.assertEqual(self._register("Blue-Falcon-Rides-7").status_code, 201)
        self.assertTrue(User.objects.get(username="new_person").check_password("Blue-Falcon-Rides-7"))


class LogoutTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="leaver", password="pw12345678")
        self.refresh = str(RefreshToken.for_user(self.user))

    def _refresh(self):
        return self.client.post("/api/auth/refresh/", {"refresh": self.refresh}, format="json")

    def test_refresh_token_stops_working_after_logout(self):
        self.assertEqual(self._refresh().status_code, 200)
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": self.refresh}, format="json").status_code, 204)
        self.assertEqual(self._refresh().status_code, 401)

    def test_logout_is_safe_to_repeat_and_with_bad_tokens(self):
        for body in ({"refresh": self.refresh}, {"refresh": self.refresh}, {"refresh": "garbage"}, {}):
            self.assertEqual(self.client.post("/api/auth/logout/", body, format="json").status_code, 204)

    def test_another_session_of_the_same_user_keeps_working(self):
        other = str(RefreshToken.for_user(self.user))
        self.client.post("/api/auth/logout/", {"refresh": self.refresh}, format="json")
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": other}, format="json").status_code, 200)


def image_file(name="a.jpg", fmt="JPEG", size=(5, 5)):
    buffer = io.BytesIO()
    Image.new("RGB", size).save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


# The accepted photos are really saved: into a folder of the test's own, never the live one.
MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class UploadLimitTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s12", password="pw12345678", is_staff=True))

    def _post(self, images):
        return self.client.post("/api/employee/properties/", {"title": "عقار", "images": images}, format="multipart")

    def test_normal_images_are_accepted(self):
        self.assertEqual(self._post([image_file(), image_file("b.png", "PNG"), image_file("c.webp", "WEBP")]).status_code, 201)

    def test_too_many_images_are_refused(self):
        resp = self._post([image_file(f"{i}.jpg") for i in range(21)])
        self.assertEqual(resp.status_code, 400)
        self.assertIn("20", resp.data["images"][0])

    def test_oversized_image_is_refused(self):
        with mock.patch.object(api_serializers, "MAX_IMAGE_BYTES", 10):
            self.assertEqual(self._post([image_file()]).status_code, 400)

    def test_format_is_judged_by_content_not_the_file_name(self):
        self.assertEqual(self._post([image_file("looks-fine.jpg", "GIF")]).status_code, 400)
        fake = SimpleUploadedFile("a.jpg", b"<svg onload=alert(1)>", content_type="image/jpeg")
        self.assertEqual(self._post([fake]).status_code, 400)
        self.assertEqual(Property.objects.count(), 0)


class TimezoneTests(SimpleTestCase):
    def test_platform_runs_on_riyadh_time(self):
        self.assertEqual(str(timezone.get_default_timezone()), "Asia/Riyadh")
