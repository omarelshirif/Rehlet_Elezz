import shutil
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from listings.models import Property, PropertyVideo
from listings.videos import looks_like_video

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
MEDIA = tempfile.mkdtemp()


def mp4(name="land.mp4", data=MP4):
    return SimpleUploadedFile(name, data, content_type="video/mp4")


@override_settings(MEDIA_ROOT=MEDIA)
class PropertyVideoTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="s1", password="pw12345678", is_staff=True))
        self.prop = Property.objects.create(title="أرض", city="الرياض", is_agency_property=True)
        self.url = f"/api/employee/properties/{self.prop.id}/videos/"

    def test_upload_show_and_delete(self):
        res = self.client.post(self.url, {"videos": [mp4()]}, format="multipart")
        self.assertEqual(res.status_code, 201, res.data)
        [video] = res.data
        self.assertTrue(video["url"].endswith(".mp4"))
        detail = self.client.get(f"/api/employee/properties/{self.prop.id}/").data
        self.assertEqual([v["id"] for v in detail["videos"]], [video["id"]])
        public = self.client.get(f"/api/properties/{self.prop.id}/").data
        self.assertEqual(len(public["videos"]), 1)
        path = PropertyVideo.objects.get().video.path
        self.assertEqual(self.client.delete(f"{self.url}{video['id']}/").status_code, 204)
        self.assertFalse(PropertyVideo.objects.exists())
        import os
        self.assertFalse(os.path.exists(path))  # the file goes with it

    def test_videos_staff_changed_on_a_synced_listing_are_left_to_staff(self):
        self.assertEqual(self.client.post(self.url, {"videos": [mp4()]}, format="multipart").status_code, 201)
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.staff_edited_fields, [])  # our own listing: no sync to hold back
        synced = Property.objects.create(title="شقة", city="الرياض", external_id="a" * 24, is_agency_property=True)
        video = PropertyVideo.objects.create(property=synced, video=mp4())
        url = f"/api/employee/properties/{synced.id}/videos/{video.id}/"
        self.assertEqual(self.client.delete(url).status_code, 204)
        synced.refresh_from_db()
        self.assertEqual(synced.staff_edited_fields, ["videos"])

    def test_rejects_what_is_not_a_video_and_too_many(self):
        for upload in (mp4("land.exe"), mp4("land.mp4", b"not a video at all, just text")):
            self.assertEqual(self.client.post(self.url, {"videos": [upload]}, format="multipart").status_code, 400)
        for _ in range(5):
            PropertyVideo.objects.create(property=self.prop, video=mp4())
        self.assertEqual(self.client.post(self.url, {"videos": [mp4()]}, format="multipart").status_code, 400)

    def test_staff_only(self):
        self.client.force_authenticate(User.objects.create_user(username="c1", password="pw12345678"))
        self.assertEqual(self.client.post(self.url, {"videos": [mp4()]}, format="multipart").status_code, 403)

    def test_copy_sends_photos_then_videos(self):
        image = self.prop.images.create(image="properties/images/p.jpg")
        video = PropertyVideo.objects.create(property=self.prop, video=mp4())
        with mock.patch("listings.api.views.copy_photos", return_value=2) as copy:
            res = self.client.post("/api/employee/photos/copy/", {"image_ids": [image.id], "video_ids": [video.id]}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(copy.call_args.args, ([image], [video]))
        with mock.patch("listings.api.views.copy_photos", return_value=1):
            only_video = self.client.post("/api/employee/photos/copy/", {"video_ids": [video.id]}, format="json")
        self.assertEqual(only_video.status_code, 200)

    def test_recognises_video_files(self):
        self.assertTrue(looks_like_video(MP4))
        self.assertTrue(looks_like_video(b"\x1a\x45\xdf\xa3" + b"\x00" * 12))
        self.assertFalse(looks_like_video(b"\xff\xd8\xff\xe0 JPEG data"))
