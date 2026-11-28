import tempfile
from collections import Counter
from datetime import timedelta
from io import BytesIO, StringIO
from unittest import mock

from PIL import Image

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from listings.management.commands import sync_dealapp_marketing as marketing
from listings.management.commands.check_listings import Command as CheckCommand
from listings.matcher import run_pending_matches
from listings.models import Customer, Property, PropertyMatch, PropertyRequest, SyncProgress

RIYADH = {"name_ar": "الرياض"}


def entry(ad_id, kind, created=None, city=RIYADH, **ad):
    item = {
        "createdAt": (created or timezone.now()).isoformat(),
        "ad": {
            "_id": ad_id, "propertyType": {"propertyType_ar": "شقة"}, "purpose": "SALE",
            "city": city, "district": {"name_ar": "الملقا"}, "price": 400000, "area": 150,
            "media": {"main": {"url": "https://x/a.jpg"}}, **ad,
        },
    }
    if kind == Property.BROKER:
        item["commissionSharePercentage"] = 50
        item["ad"]["advertiser"] = {"name": "مكتب", "phone": "0501234567"}
    return item


def page(rows, last=True):
    return {"data": rows, "totalPages": 1, "hasNextPage": not last}


@override_settings(DEALAPP_TOKEN="test-token")
class MarketingSyncTests(APITestCase):
    def run_sync(self, owners, brokers):
        feeds = {"marketing-requests": owners, "broker-marketing-requests": brokers}

        def fake_get(command, client, endpoint, params):
            pages = feeds[endpoint]
            return pages[params["page"] - 1] if params["page"] <= len(pages) else page([])

        with mock.patch.object(marketing.Command, "_get", fake_get), \
                mock.patch.object(marketing.Command, "_download_photos"), \
                mock.patch.object(marketing.time, "sleep"):
            call_command("sync_dealapp_marketing", stdout=StringIO())

    def test_saves_both_kinds_in_riyadh_only(self):
        self.run_sync(
            owners=[page([entry("a" * 24, Property.OWNER), entry("b" * 24, Property.OWNER, city={"name_ar": "جدة"})])],
            brokers=[page([entry("c" * 24, Property.BROKER)])],
        )
        owner = Property.objects.get(external_id="a" * 24)
        broker = Property.objects.get(external_id="c" * 24)
        self.assertEqual((owner.listing_kind, owner.district, owner.price_value), (Property.OWNER, "الملقا", 400000))
        self.assertIsNone(owner.advertiser_phone)  # DealApp keeps it until the owner accepts our proposal
        self.assertEqual((broker.listing_kind, broker.commission_share), (Property.BROKER, 50))
        self.assertIn("ad-details", broker.link)
        self.assertFalse(Property.objects.filter(external_id="b" * 24).exists())

    def test_saves_the_owner_number_once_dealapp_hands_it_over(self):
        accepted = {**entry("a" * 24, Property.OWNER), "ownerPhone": "+966501234567", "createdBy": {"name": "فهد"}}
        hidden = {**entry("d" * 24, Property.OWNER), "ownerPhone": None, "createdBy": {"name": "سعد"}}
        self.run_sync(owners=[page([accepted, hidden])], brokers=[page([])])
        owner = Property.objects.get(external_id="a" * 24)
        self.assertEqual((owner.advertiser_phone, owner.advertiser_name), ("+966501234567", "فهد"))
        waiting = Property.objects.get(external_id="d" * 24)
        self.assertEqual((waiting.advertiser_phone, waiting.advertiser_name), (None, None))

    def accepted_entry(self, ad_id, phone="+966501234567", owner_id="u" * 24, **more):
        return {
            **entry(ad_id, Property.OWNER), "ownerPhone": phone, "proposal": {"status": "ACCEPTED"},
            "createdBy": {"_id": owner_id, "name": "فهد"}, **more,
        }

    def test_a_listing_whose_owner_accepted_our_proposal_becomes_ours(self):
        pending = {**entry("d" * 24, Property.OWNER), "proposal": {"status": "PENDING"}}
        self.run_sync(owners=[page([self.accepted_entry("a" * 24), pending])], brokers=[page([])])
        ours = Property.objects.get(external_id="a" * 24)
        self.assertEqual((ours.listing_kind, ours.is_agency_property, ours.is_active), (Property.AD, True, True))
        self.assertEqual(
            (ours.owner.phone, ours.owner.name, ours.owner.identity, ours.owner.external_id),
            ("+966501234567", "فهد", Customer.OWNER, "u" * 24),
        )
        waiting = Property.objects.get(external_id="d" * 24)
        self.assertEqual((waiting.listing_kind, waiting.is_agency_property, waiting.owner), (Property.OWNER, False, None))

    def test_an_owner_already_on_file_is_not_added_twice(self):
        by_number = Customer.objects.create(name="فهد العنزي", phone="0501234567")
        from_request = Customer.objects.create(name="سعد", external_id="v" * 24)
        self.run_sync(owners=[page([
            self.accepted_entry("a" * 24),
            self.accepted_entry("d" * 24, phone="0509999999", owner_id="v" * 24),
        ])], brokers=[page([])])
        self.assertEqual(Property.objects.get(external_id="a" * 24).owner, by_number)
        from_request.refresh_from_db()
        self.assertEqual(Property.objects.get(external_id="d" * 24).owner, from_request)
        self.assertEqual((from_request.phone, from_request.phone_pulled_at), ("+966509999999", None))
        self.assertEqual(Customer.objects.count(), 2)

    def full_scan(self, *owners):
        SyncProgress.objects.filter(task="marketing").update(last_full_scan_at=timezone.now() - timedelta(days=2))
        self.run_sync(owners=[page(list(owners))], brokers=[page([])])

    def test_ours_ends_when_it_leaves_dealapp_list_and_is_up_again_if_it_returns(self):
        self.run_sync(owners=[page([self.accepted_entry("a" * 24), entry("d" * 24, Property.OWNER)])], brokers=[page([])])
        self.full_scan(entry("d" * 24, Property.OWNER))
        ours = Property.objects.get(external_id="a" * 24)
        self.assertEqual((ours.listing_kind, ours.is_agency_property, ours.is_active), (Property.AD, True, False))
        self.assertIsNotNone(ours.source_ended_at)
        self.full_scan(self.accepted_entry("a" * 24), entry("d" * 24, Property.OWNER))
        ours.refresh_from_db()
        self.assertEqual((ours.listing_kind, ours.is_agency_property, ours.is_active), (Property.AD, True, True))

    def test_ours_is_an_owners_listing_again_when_the_proposal_ends(self):
        request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="C", phone="0590000887"),
            purpose="للبيع", property_type="شقة", request_type="شراء", city="الرياض", district="الملقا",
        )
        self.run_sync(owners=[page([self.accepted_entry("a" * 24), self.accepted_entry("d" * 24, phone="0509999999")])], brokers=[page([])])
        # Queued again: a new listing is marked matched as it arrives.
        Property.objects.update(image_count=1, matched_at=None)
        run_pending_matches()
        request_obj.refresh_from_db()
        self.assertEqual((request_obj.owner_matches, request_obj.visible_matches), (0, 2))

        expired = {**entry("a" * 24, Property.OWNER), "proposal": {"status": "EXPIRED"}}
        self.full_scan(expired, entry("d" * 24, Property.OWNER))  # the other's proposal is gone altogether
        for listing in Property.objects.all():
            self.assertEqual(
                (listing.listing_kind, listing.is_agency_property, listing.owner_accepted, listing.is_active),
                (Property.OWNER, False, False, True),
            )
        self.assertEqual(Property.objects.get(external_id="a" * 24).advertiser_phone, "+966501234567")
        request_obj.refresh_from_db()
        self.assertEqual((request_obj.owner_matches, request_obj.visible_matches), (2, 0))

    def test_a_listing_staff_made_ours_stays_ours_whatever_dealapp_says(self):
        self.run_sync(owners=[page([entry("a" * 24, Property.OWNER), entry("d" * 24, Property.OWNER)])], brokers=[page([])])
        Property.objects.filter(external_id="a" * 24).update(is_agency_property=True)
        self.full_scan(entry("a" * 24, Property.OWNER), entry("d" * 24, Property.OWNER))
        self.full_scan(entry("d" * 24, Property.OWNER))
        ours = Property.objects.get(external_id="a" * 24)
        self.assertEqual((ours.listing_kind, ours.is_agency_property, ours.is_active), (Property.AD, True, True))

    def test_a_short_list_does_not_end_ours_either(self):
        rows = [entry(f"{i:024x}", Property.OWNER) for i in range(30)]
        self.run_sync(owners=[page([self.accepted_entry("a" * 24), *rows])], brokers=[page([])])
        self.full_scan(rows[0])
        self.assertTrue(Property.objects.get(external_id="a" * 24).is_active)

    def test_moving_to_ours_moves_its_matches_to_the_ads_list(self):
        request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="C", phone="0590000888"),
            purpose="للبيع", property_type="شقة", request_type="شراء", city="الرياض", district="الملقا",
        )
        self.run_sync(owners=[page([entry("a" * 24, Property.OWNER)])], brokers=[page([])])
        Property.objects.filter(external_id="a" * 24).update(image_count=1, matched_at=None)
        run_pending_matches()
        request_obj.refresh_from_db()
        self.assertEqual((request_obj.owner_matches, request_obj.visible_matches), (1, 0))
        SyncProgress.objects.filter(task="marketing").update(last_full_scan_at=timezone.now() - timedelta(days=2))
        self.run_sync(owners=[page([self.accepted_entry("a" * 24)])], brokers=[page([])])
        request_obj.refresh_from_db()
        self.assertEqual((request_obj.owner_matches, request_obj.visible_matches), (0, 1))

    def test_a_later_read_without_the_number_keeps_the_saved_one(self):
        accepted = {**entry("a" * 24, Property.OWNER), "ownerPhone": "0501234567"}
        self.run_sync(owners=[page([accepted])], brokers=[page([])])
        SyncProgress.objects.filter(task="marketing").update(last_full_scan_at=timezone.now() - timedelta(days=2))
        self.run_sync(owners=[page([entry("a" * 24, Property.OWNER)])], brokers=[page([])])
        self.assertEqual(Property.objects.get(external_id="a" * 24).advertiser_phone, "+966501234567")

    def test_a_broker_listing_already_synced_as_an_ad_becomes_a_broker_listing(self):
        Property.objects.create(title="t", external_id="c" * 24, city="الرياض", purpose="للبيع", property_type="شقة")
        self.run_sync(owners=[page([])], brokers=[page([entry("c" * 24, Property.BROKER)])])
        self.assertEqual(Property.objects.get(external_id="c" * 24).listing_kind, Property.BROKER)

    def test_full_scan_takes_out_what_left_each_list(self):
        self.run_sync(
            owners=[page([entry("a" * 24, Property.OWNER), entry("d" * 24, Property.OWNER)])],
            brokers=[page([entry("c" * 24, Property.BROKER), entry("e" * 24, Property.BROKER)])],
        )
        SyncProgress.objects.filter(task="marketing").update(last_full_scan_at=timezone.now() - timedelta(days=2))
        self.run_sync(owners=[page([entry("a" * 24, Property.OWNER)])], brokers=[page([entry("c" * 24, Property.BROKER)])])
        ended_owner = Property.objects.get(external_id="d" * 24)
        former_broker = Property.objects.get(external_id="e" * 24)
        self.assertFalse(ended_owner.is_active)
        self.assertEqual((former_broker.listing_kind, former_broker.is_active), (Property.AD, True))
        self.assertIsNone(former_broker.source_checked_at)  # the daily check confirms it as an ad

    def test_hourly_run_stops_at_what_it_already_read(self):
        self.run_sync(owners=[page([])], brokers=[page([])])
        old = timezone.now() - timedelta(days=3)
        self.run_sync(
            owners=[page([entry("a" * 24, Property.OWNER), entry("d" * 24, Property.OWNER, created=old)])],
            brokers=[page([])],
        )
        self.assertTrue(Property.objects.filter(external_id="a" * 24).exists())
        self.assertFalse(Property.objects.filter(external_id="d" * 24).exists())

    def test_rate_limit_stops_without_moving_the_checkpoint(self):
        def limited(command, client, endpoint, params):
            raise marketing.RateLimited()

        with mock.patch.object(marketing.Command, "_get", limited), self.assertRaises(CommandError):
            call_command("sync_dealapp_marketing", stdout=StringIO())
        self.assertIsNone(SyncProgress.objects.get(task="marketing").checkpoint)

    def test_a_short_list_does_not_end_everything(self):
        self.run_sync(owners=[page([entry(f"{i:024x}", Property.OWNER) for i in range(30)])], brokers=[page([])])
        SyncProgress.objects.filter(task="marketing").update(last_full_scan_at=timezone.now() - timedelta(days=2))
        self.run_sync(owners=[page([entry(f"{0:024x}", Property.OWNER)])], brokers=[page([])])
        self.assertEqual(Property.objects.filter(listing_kind=Property.OWNER, is_active=True).count(), 30)

    def test_takes_every_photo_and_fills_in_only_the_missing_ones(self):
        ad_id = "a" * 24
        extra = [{"url": f"https://x/{n}.jpg", "type": "IMAGE"} for n in range(2, 6)]
        extra.insert(1, {"url": "https://x/clip.mp4", "type": "VIDEO"})
        item = entry(ad_id, Property.OWNER, media={"main": {"url": "https://x/1.jpg", "type": "IMAGE"}, "extra": extra})
        command = marketing.Command()
        with mock.patch.object(marketing.Command, "_download_photos") as download:
            command._save(None, Property.OWNER, ad_id, item, None)
        self.assertEqual([url for _, url in download.call_args.args[3]], [f"https://x/{n}.jpg" for n in range(1, 6)])

        # Photo 3 didn't download last time; the rest are saved, one under a name Django made unique.
        prop = Property.objects.get(external_id=ad_id)
        for name in (f"mkt_{ad_id}_img_1.jpg", f"mkt_{ad_id}_img_2_Xy12.jpg", f"mkt_{ad_id}_img_4.jpg", f"mkt_{ad_id}_img_5.jpg"):
            prop.images.create(image=f"properties/images/{name}")
        with mock.patch.object(marketing.Command, "_download_photos") as download:
            command._save(None, Property.OWNER, ad_id, item, None)
        self.assertEqual(download.call_args.args[3], [(3, "https://x/3.jpg")])

        prop.images.create(image=f"properties/images/mkt_{ad_id}_img_3.jpg")
        with mock.patch.object(marketing.Command, "_download_photos") as download:
            command._save(None, Property.OWNER, ad_id, item, None)
        download.assert_not_called()

    def test_an_untyped_video_is_skipped_and_the_photos_after_it_keep_their_numbers(self):
        ad = {"media": {"main": {"url": "https://x/1.jpg"}, "extra": [
            {"url": "https://x/clip.MP4?v=2"}, {"url": "https://x/3.webp", "type": "IMAGE"},
        ]}}
        self.assertEqual(marketing.numbered_photos(ad), [(1, "https://x/1.jpg"), (3, "https://x/3.webp")])

    def test_a_photo_the_host_does_not_call_a_photo_is_still_saved(self):
        picture = BytesIO()
        Image.new("RGB", (40, 30), "white").save(picture, "WEBP")
        answers = {
            "https://x/1.webp": ("application/octet-stream", picture.getvalue()),
            "https://x/2.bin": ("application/octet-stream", b"not a picture at all"),
            "https://x/3.mov": ("application/octet-stream", b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 20),
        }

        class Client:
            def get(self, url, **kwargs):
                content_type, content = answers[url]
                return mock.Mock(status_code=200, headers={"content-type": content_type}, content=content)

        prop = Property.objects.create(title="t", external_id="a" * 24, city="الرياض")
        command = marketing.Command()
        command.photo_failures = Counter()
        with mock.patch.object(marketing.time, "sleep"), override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
            command._download_photos(Client(), prop, "a" * 24, list(enumerate(answers, start=1)))
        self.assertEqual(prop.images.count(), 1)
        self.assertIn("img_1", prop.images.get().image.name)
        self.assertEqual(dict(command.photo_failures), {"HTTP 200": 1})  # the junk file; the video is no failure

    def test_lists_a_listing_videos_under_names_that_do_not_depend_on_their_place(self):
        ad = {"_id": "a" * 24, "media": {"main": {"url": "https://x/1.jpg", "type": "IMAGE"}, "extra": [
            {"url": "https://x/up/9f-2c_clip.qt", "type": "VIDEO"}, {"url": "https://x/tour.MP4?v=2"}, {"url": "https://x/3.webp"},
        ]}}
        self.assertEqual(marketing.listed_videos(ad), [
            (f"mkt_{'a' * 24}_vid_9f2cclip", "https://x/up/9f-2c_clip.qt"), (f"mkt_{'a' * 24}_vid_tour", "https://x/tour.MP4?v=2"),
        ])
        quicktime = b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 20
        self.assertEqual(marketing.video_suffix("https://x/up/clip.qt", quicktime), ".mov")
        self.assertEqual(marketing.video_suffix("https://x/tour.MP4?v=2", quicktime), ".mp4")
        self.assertEqual(marketing.video_suffix("https://x/file", b"\x1a\x45\xdf\xa3" + b"\x00" * 20), ".webm")

    def test_our_listings_take_their_videos_once_and_other_listings_none(self):
        quicktime = b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 64
        media = {"main": {"url": "https://x/up/clip.qt", "type": "VIDEO"}, "extra": []}
        ours_id, other_id = "a" * 24, "d" * 24
        ours = {**self.accepted_entry(ours_id), "ad": {**entry(ours_id, Property.OWNER)["ad"], "media": media}}
        other = entry(other_id, Property.OWNER, media=media)
        command = marketing.Command()
        command.moved_to_ours, command.video_failures = 0, Counter()
        with override_settings(MEDIA_ROOT=tempfile.mkdtemp()), \
                mock.patch.object(marketing.Command, "_fetch_video", return_value=quicktime) as fetch:
            for _ in range(2):  # the second read finds it saved
                command._save(None, Property.OWNER, ours_id, ours, None)
                command._save(None, Property.OWNER, other_id, other, None)
            self.assertEqual(fetch.call_count, 1)
            [video] = Property.objects.get(external_id=ours_id).videos.all()
            self.assertTrue(video.video.name.endswith("_vid_clip.mov"), video.video.name)
            self.assertFalse(Property.objects.get(external_id=other_id).videos.exists())

            # A video staff removed is not brought back, and a file that isn't a video is not saved.
            video.delete()
            Property.objects.filter(external_id=ours_id).update(staff_edited_fields=["videos"])
            command._save(None, Property.OWNER, ours_id, ours, None)
            self.assertEqual(fetch.call_count, 1)
            Property.objects.filter(external_id=ours_id).update(staff_edited_fields=[])
            fetch.return_value = b"<html>not a video</html>"
            command._save(None, Property.OWNER, ours_id, ours, None)
            self.assertFalse(Property.objects.get(external_id=ours_id).videos.exists())
            self.assertEqual(sum(command.video_failures.values()), 1)

    def test_a_broker_listing_with_photos_from_the_ads_sync_gets_no_second_copy(self):
        ad_id = "c" * 24
        prop = Property.objects.create(title="t", external_id=ad_id, city="الرياض")
        prop.images.create(image=f"properties/images/ad_{ad_id}_img_1.jpg")
        with mock.patch.object(marketing.Command, "_download_photos") as download:
            marketing.Command()._save(None, Property.BROKER, ad_id, entry(ad_id, Property.BROKER), None)
        download.assert_not_called()

    def test_source_check_leaves_owner_and_broker_listings_alone(self):
        for ad_id, kind in (("a" * 24, Property.OWNER), ("c" * 24, Property.BROKER), ("f" * 24, Property.AD)):
            Property.objects.create(title="t", external_id=ad_id, city="الرياض", listing_kind=kind)
        self.assertEqual([ext for _, ext in CheckCommand()._batch("dealapp")], ["f" * 24])


class MatchListsByKindTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="k1", password="pw12345678", is_staff=True))
        self.request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="C", phone="0590000888"),
            purpose="للبيع", property_type="شقة", request_type="شراء", city="الرياض", district="الملقا",
        )
        for ad_id, kind in (("p1", Property.AD), ("p2", Property.OWNER), ("p3", Property.OWNER), ("p4", Property.BROKER)):
            Property.objects.create(
                title="t", external_id=ad_id, city="الرياض", purpose="للبيع", property_type="شقة",
                district="الملقا", price_display="400,000", listing_kind=kind, image_count=1,
            )
        run_pending_matches()

    def _list(self, kind=""):
        return self.client.get(f"/api/employee/matches/?kind={kind}").data

    def test_each_list_counts_its_own_listings(self):
        self.assertEqual(PropertyMatch.objects.filter(request=self.request_obj).count(), 4)
        for kind, expected in (("", 1), ("owner", 2), ("broker", 1)):
            data = self._list(kind)
            self.assertEqual(data["total_matches_found"], expected, kind)
            self.assertEqual([row["total_matches"] for row in data["matches"]], [expected], kind)

    def test_a_request_with_no_listing_of_that_kind_is_left_out(self):
        Property.objects.filter(listing_kind=Property.BROKER).delete()
        self.assertEqual(self._list("broker")["count"], 0)
        self.assertEqual(self._list("owner")["count"], 1)

    def test_request_page_shows_only_that_kind(self):
        url = f"/api/employee/requests/{self.request_obj.id}/matches/"
        for query, expected in (("", Property.AD), ("?kind=owner", Property.OWNER), ("?kind=broker", Property.BROKER)):
            kinds = {row["property"]["listing_kind"] for row in self.client.get(url + query).data["matches"]}
            self.assertEqual(kinds, {expected}, query)

    def test_property_lists_are_separate(self):
        for query, expected in (("", {"p1"}), ("?kind=owner", {"p2", "p3"}), ("?kind=broker", {"p4"})):
            rows = self.client.get(f"/api/employee/properties/{query}").data["results"]
            ids = set(Property.objects.filter(id__in=[row["id"] for row in rows]).values_list("external_id", flat=True))
            self.assertEqual(ids, expected, query)

    def test_badges_count_each_kind_on_its_own(self):
        data = self.client.get("/api/employee/alerts/").data
        self.assertEqual(
            (data["new_matches"], data["new_owner_matches"], data["new_broker_matches"]), (1, 2, 1)
        )
        self.assertEqual(
            (data["new_properties"], data["new_owner_properties"], data["new_broker_properties"]), (1, 2, 1)
        )

    def test_each_list_shows_what_was_sent_to_the_customer_from_any_list(self):
        self.assertEqual([row["sent_matches"] for row in self._list("owner")["matches"]], [0])
        PropertyMatch.objects.filter(property__external_id__in=["p1", "p4"]).update(is_sent_to_customer=True)
        for kind in ("", "owner", "broker"):
            self.assertEqual([row["sent_matches"] for row in self._list(kind)["matches"]], [2], kind)

    def test_sent_filter_looks_at_every_list(self):
        self.assertEqual((self._list("owner&sent=yes")["count"], self._list("owner&sent=no")["count"]), (0, 1))
        PropertyMatch.objects.filter(property__external_id="p4").update(is_sent_to_customer=True)
        for kind in ("", "owner", "broker"):
            self.assertEqual((self._list(f"{kind}&sent=yes")["count"], self._list(f"{kind}&sent=no")["count"]), (1, 0))

    def test_serious_filter_keeps_only_serious_requests(self):
        self.assertEqual(self._list("&serious=yes")["count"], 0)
        PropertyRequest.objects.filter(pk=self.request_obj.pk).update(is_serious=True)
        self.assertEqual(self._list("&serious=yes")["count"], 1)

    def test_identity_filter_keeps_the_chosen_kinds_of_customer(self):
        self.assertEqual(self._list("&identity=owner")["count"], 0)
        Customer.objects.filter(requests=self.request_obj).update(identity=Customer.OWNER)
        self.assertEqual(self._list("&identity=owner,broker")["count"], 1)
        self.assertEqual(self._list("&identity=seeker")["count"], 0)
        # An unknown value is ignored rather than emptying the list.
        self.assertEqual(self._list("&identity=nobody")["count"], 1)
        self.assertIn({"value": "owner", "count": 1}, self._list()["filter_options"]["identities"])

    def test_count_filter_reads_the_list_own_numbers(self):
        self.assertEqual(self._list("owner&count_min=2")["count"], 1)
        self.assertEqual(self._list("broker&count_min=2")["count"], 0)
