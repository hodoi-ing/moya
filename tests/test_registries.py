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
    """Replace the request layer; the address policy is stubbed out too."""

    return mock.patch("moya.registries.open_url", **kwargs)


class OfflineTestCase(unittest.TestCase):
    """Every test here runs without DNS and without a socket."""

    def setUp(self):
        patcher = mock.patch("moya.registries.host_is_public", return_value=(True, ""))
        patcher.start()
        self.addCleanup(patcher.stop)


class NpmTests(OfflineTestCase):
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

    def test_response_body_is_read_with_a_cap(self):
        response = FakeResponse(200)
        with mock.patch.object(response, "read", return_value=b"{}") as read:
            with patch_urlopen(return_value=response):
                RegistryClient().npm("express")
        self.assertEqual(read.call_args[0][0], 64 * 1024)


class PypiTests(OfflineTestCase):
    def test_url_and_missing(self):
        with patch_urlopen(side_effect=http_error(404)) as urlopen:
            result = RegistryClient().pypi("definitely-not-real")
        self.assertTrue(result.missing)
        self.assertIn("pypi.org/pypi/definitely-not-real/json", urlopen.call_args[0][0].full_url)

    def test_found(self):
        with patch_urlopen(return_value=FakeResponse(200)):
            self.assertTrue(RegistryClient().pypi("flask").found)


class GithubTests(OfflineTestCase):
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

        def fake_open(request, timeout=None):
            captured["url"] = request.full_url
            captured["auth"] = request.get_header("Authorization")
            return FakeResponse(200)

        with patch_urlopen(side_effect=fake_open):
            RegistryClient(github_token="t0ken").github_repo("actions/checkout")
        self.assertEqual(captured["auth"], "Bearer t0ken")

    def test_token_is_never_sent_to_another_host(self):
        seen = []

        def fake_open(request, timeout=None):
            seen.append((request.full_url, request.get_header("Authorization")))
            return FakeResponse(200)

        with patch_urlopen(side_effect=fake_open):
            client = RegistryClient(github_token="t0ken")
            client.npm("express")
            client.pypi("flask")
        self.assertEqual([auth for _url, auth in seen], [None, None])


class DockerTests(OfflineTestCase):
    def test_official_image_uses_library_path(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            result = RegistryClient().docker("nginx")
        self.assertTrue(result.found)
        self.assertIn("hub.docker.com/v2/repositories/library/nginx", urlopen.call_args[0][0].full_url)

    def test_namespaced_image(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            RegistryClient().docker("bitnami/nginx")
        self.assertIn("repositories/bitnami/nginx", urlopen.call_args[0][0].full_url)

    def test_tag_lookup(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            result = RegistryClient().docker("python", "3.12-slim")
        self.assertTrue(result.found)
        self.assertIn("repositories/library/python/tags/3.12-slim", urlopen.call_args[0][0].full_url)

    def test_missing_tag_but_real_image(self):
        def fake_open(request, timeout=None):
            if "/tags/" in request.full_url:
                raise http_error(404)
            return FakeResponse(200)

        with patch_urlopen(side_effect=fake_open):
            result = RegistryClient().docker("python", "9.9.9")
        self.assertTrue(result.missing)
        self.assertEqual(result.kind, "docker-tag")
        self.assertIn("no such tag", result.reason)

    def test_missing_image_is_reported_as_a_missing_image(self):
        with patch_urlopen(side_effect=http_error(404)):
            result = RegistryClient().docker("imaginary-moya/base-image", "9.9.9")
        self.assertTrue(result.missing)
        self.assertEqual(result.kind, "")
        self.assertIn("not found", result.reason)

    def test_missing_image(self):
        with patch_urlopen(side_effect=http_error(404)):
            self.assertTrue(RegistryClient().docker("imaginary-moya/base-image", "9.9.9").missing)

    def test_another_registry_is_not_guessed_at(self):
        with patch_urlopen(side_effect=AssertionError("must not be requested")) as urlopen:
            result = RegistryClient().docker("ghcr.io/owner/image", "1")
        self.assertTrue(result.unknown)
        self.assertFalse(urlopen.called)


class UrlTests(OfflineTestCase):
    def test_head_falls_back_to_get(self):
        methods = []

        def fake_open(request, timeout=None):
            methods.append(request.get_method())
            if request.get_method() == "HEAD":
                raise http_error(405)
            return FakeResponse(200)

        with patch_urlopen(side_effect=fake_open):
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

        def fake_open(request, timeout=None):
            seen["url"] = request.full_url
            seen["ascii"] = request.full_url.isascii()
            return FakeResponse(404)

        with patch_urlopen(side_effect=fake_open):
            result = RegistryClient().url("https://github.com/내이름/내저장소")
        self.assertTrue(result.missing)
        self.assertTrue(seen["ascii"], seen["url"])

    def test_blocked_site_is_unknown(self):
        with patch_urlopen(side_effect=http_error(403)):
            self.assertTrue(RegistryClient().url("https://example.org/private").unknown)

    def test_redirect_is_not_treated_as_success(self):
        with patch_urlopen(side_effect=http_error(302)):
            result = RegistryClient().url("https://example.org/moved")
        self.assertTrue(result.unknown)


class CacheTests(OfflineTestCase):
    def test_a_name_is_asked_once_even_across_ecosystems(self):
        with patch_urlopen(return_value=FakeResponse(200)) as urlopen:
            client = RegistryClient()
            client.npm("express")
            client.pypi("express")
        self.assertEqual(urlopen.call_count, 2)
        with patch_urlopen(return_value=FakeResponse(200)) as again:
            client.npm("express")
        self.assertEqual(again.call_count, 0)

    def test_timeout_is_clamped(self):
        self.assertEqual(RegistryClient(timeout=0).timeout, 1.0)
        self.assertEqual(RegistryClient(timeout=999).timeout, 60.0)
        self.assertEqual(RegistryClient(timeout="nonsense").timeout, 10.0)


if __name__ == "__main__":
    unittest.main()
