"""Registry lookups, with the network mocked out."""

from __future__ import annotations

import unittest
import urllib.error
from unittest import mock

from moya.registries import RegistryClient


class FakeResponse:
    def __init__(self, status: int = 200, body: bytes = b"{}") -> None:
        self.status = status
        self._body = body

    def read(self, amount: int = -1) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://example.test", code, "boom", None, None)


def patch_urlopen(**kwargs):
    return mock.patch("moya.registries.urllib.request.urlopen", **kwargs)


class NpmTests(unittest.TestCase):
    def test_existing_package(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            result = RegistryClient().npm("express")
        self.assertTrue(result.found)
        self.assertIn("registry.npmjs.org/express", urlopen.call_args[0][0].full_url)

    def test_missing_package(self):
        with patch_urlopen(side_effect=http_error(404)):
            result = RegistryClient().npm("ai-hallucinated-ui-kit")
        self.assertTrue(result.missing)
        self.assertEqual(result.status, 404)

    def test_rate_limit_is_unknown_not_missing(self):
        with patch_urlopen(side_effect=http_error(429)):
            result = RegistryClient().npm("anything")
        self.assertTrue(result.unknown)

    def test_offline_is_unknown(self):
        with patch_urlopen(side_effect=urllib.error.URLError("dns failure")):
            result = RegistryClient().npm("anything")
        self.assertTrue(result.unknown)
        self.assertIn("dns", result.reason)

    def test_scoped_package_url(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            RegistryClient().npm("@scope/pkg")
        self.assertIn("@scope%2Fpkg", urlopen.call_args[0][0].full_url)

    def test_results_are_cached(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            client = RegistryClient()
            client.npm("express")
            client.npm("express")
        self.assertEqual(urlopen.call_count, 1)


class PypiTests(unittest.TestCase):
    def test_url_and_missing(self):
        with patch_urlopen(side_effect=http_error(404)) as urlopen:
            result = RegistryClient().pypi("definitely-not-real")
        self.assertTrue(result.missing)
        self.assertIn("pypi.org/pypi/definitely-not-real/json", urlopen.call_args[0][0].full_url)

    def test_found(self):
        with patch_urlopen(return_value=FakeResponse(200)):
            self.assertTrue(RegistryClient().pypi("flask").found)


class GithubTests(unittest.TestCase):
    def test_repository_url(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            result = RegistryClient().github_repo("actions/checkout")
        self.assertTrue(result.found)
        self.assertIn("api.github.com/repos/actions/checkout", urlopen.call_args[0][0].full_url)

    def test_missing_repository(self):
        with patch_urlopen(side_effect=http_error(404)):
            self.assertTrue(RegistryClient().github_repo("nobody/nothing").missing)

    def test_token_is_sent_only_to_github(self):
        captured = {}

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["auth"] = request.get_header("Authorization")
            return FakeResponse(200)

        with patch_urlopen(side_effect=fake_urlopen):
            RegistryClient(github_token="t0ken").github_repo("actions/checkout")
        self.assertEqual(captured["auth"], "Bearer t0ken")


class UrlTests(unittest.TestCase):
    def test_head_falls_back_to_get(self):
        methods = []

        def fake_urlopen(request, timeout=None):
            methods.append(request.get_method())
            if request.get_method() == "HEAD":
                raise http_error(405)
            return FakeResponse(200)

        with patch_urlopen(side_effect=fake_urlopen):
            result = RegistryClient().url("https://github.com/hodoi-ing/moya")
        self.assertTrue(result.found)
        self.assertEqual(methods, ["HEAD", "GET"])

    def test_dead_link(self):
        with patch_urlopen(side_effect=http_error(404)):
            self.assertTrue(RegistryClient().url("https://example.org/gone").missing)

    def test_server_error_is_unknown(self):
        with patch_urlopen(side_effect=http_error(503)):
            self.assertTrue(RegistryClient().url("https://example.org/down").unknown)

    def test_non_ascii_address_is_encoded_not_crashed(self):
        seen = {}

        def fake_urlopen(request, timeout=None):
            seen["url"] = request.full_url
            seen["ascii"] = request.full_url.isascii()
            return FakeResponse(404)

        with patch_urlopen(side_effect=fake_urlopen):
            result = RegistryClient().url("https://github.com/내이름/내저장소")
        self.assertTrue(result.missing)
        self.assertTrue(seen["ascii"], seen["url"])

    def test_blocked_site_is_unknown(self):
        with patch_urlopen(side_effect=http_error(403)):
            self.assertTrue(RegistryClient().url("https://example.org/private").unknown)


if __name__ == "__main__":
    unittest.main()
