"""What every test runs on, so the suite is safe beside the live platform: photos go to a
folder of their own that is removed afterwards, and nothing reaches a source site or opens a
browser window. (The settings also leave the live .env unread while tests run.)"""
import shutil
import tempfile
from unittest import mock

import httpx
from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class NetworkBlocked(AssertionError):
    """A test let a real request out; it must put a stand-in where the request is made."""


def _refuse_request(transport, request, *args, **kwargs):
    raise NetworkBlocked(f"A test tried to reach {request.url.host}: put a stand-in for the request.")


async def _refuse_async_request(transport, request, *args, **kwargs):
    _refuse_request(transport, request)


def _refuse_browser(*args, **kwargs):
    raise NetworkBlocked("A test tried to open a browser window: put a stand-in for the window.")


def _guards():
    """The two ways the platform reaches outside: httpx's own transports (a test's stand-in
    transport or client is untouched) and the browser windows of Haraj and WhatsApp."""
    guards = [
        mock.patch.object(httpx.HTTPTransport, "handle_request", _refuse_request),
        mock.patch.object(httpx.AsyncHTTPTransport, "handle_async_request", _refuse_async_request),
    ]
    try:
        import playwright.sync_api
    except ImportError:
        return guards  # No browser to open on this PC.
    return [*guards, mock.patch.object(playwright.sync_api, "sync_playwright", _refuse_browser)]


class PlatformTestRunner(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self._media_folder = tempfile.mkdtemp(prefix="platform-test-media-")
        # Through override_settings, so the storage that is already loaded follows the change.
        self._media = override_settings(MEDIA_ROOT=self._media_folder)
        self._media.enable()
        self._guards = _guards()
        for guard in self._guards:
            guard.start()

    def teardown_test_environment(self, **kwargs):
        for guard in self._guards:
            guard.stop()
        self._media.disable()
        shutil.rmtree(self._media_folder, ignore_errors=True)
        super().teardown_test_environment(**kwargs)
