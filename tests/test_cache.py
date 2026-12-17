"""Speed features: parallel lookups, de-duplication and the local TTL cache."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

from moya.cache import CACHE_VERSION, LocalCache, default_cache_path
from moya.cli import main, scan
from moya.registries import RegistryClient, RegistryResult
from moya.traps import PackageMeta

from helpers import FakeClient, fixture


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


def temp_dir(test: unittest.TestCase) -> str:
    folder = tempfile.mkdtemp(prefix="moya-cache-test-")
    test.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
    return folder


def write_cache(path: str, entries: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"version": CACHE_VERSION, "saved_at": time.time(), "entries": entries}, handle)


class LocalCacheTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_dir(self)
        self.path = os.path.join(self.folder, "moya", "cache.json")

    def test_found_and_missing_round_trip(self):
        cache = LocalCache(self.path)
        self.assertTrue(cache.put("npm:express", RegistryResult(True, "", 200)))
        self.assertTrue(cache.put("pypi:reqeusts", RegistryResult(False, "not found (PyPI)", 404)))
        self.assertTrue(cache.save())

        again = LocalCache(self.path)
        found = again.get("npm:express")
        self.assertIsNotNone(found)
        self.assertTrue(found.found)
        missing = again.get("pypi:reqeusts")
        self.assertTrue(missing.missing)
        self.assertEqual(missing.reason, "not found (PyPI)")
        self.assertEqual(again.hits, 2)

    def test_unknown_and_errors_are_never_cached(self):
        cache = LocalCache(self.path)
        self.assertFalse(cache.put("npm:whatever", RegistryResult(None, "no response", None)))
        self.assertFalse(cache.put("npm:other", RegistryResult(None, "rate limited or blocked", 429)))
        self.assertIsNone(cache.get("npm:whatever"))
        self.assertTrue(cache.save())
        with open(self.path, encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertEqual(payload["entries"], {})

    def test_expired_entries_are_dropped(self):
        cache = LocalCache(self.path, ttl=0.03)
        cache.put("npm:express", RegistryResult(True, "", 200))
        time.sleep(0.05)
        self.assertIsNone(cache.get("npm:express"))
        self.assertEqual(len(cache), 0)

    def test_expired_entries_are_dropped_on_load(self):
        write_cache(
            self.path,
            {
                "npm:old": {"exists": True, "reason": "", "status": 200, "kind": "", "expires_at": time.time() - 5},
                "npm:fresh": {"exists": True, "reason": "", "status": 200, "kind": "", "expires_at": time.time() + 300},
            },
        )
        cache = LocalCache(self.path)
        self.assertIsNone(cache.get("npm:old"))
        self.assertTrue(cache.get("npm:fresh").found)

    def test_corrupt_json_falls_back_to_empty(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{this is not json")
        cache = LocalCache(self.path)
        self.assertIsNone(cache.get("npm:express"))
        self.assertTrue(cache.put("npm:express", RegistryResult(True, "", 200)))
        self.assertTrue(cache.save())
        with open(self.path, encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertIn("npm:express", payload["entries"])

    def test_bad_entry_types_are_ignored(self):
        write_cache(
            self.path,
            {
                "npm:str": {"exists": "yes", "expires_at": time.time() + 300},
                "npm:list": ["not", "a", "dict"],
                "npm:nonexpiry": {"exists": True, "expires_at": "soon"},
                "npm:good": {"exists": False, "reason": "not found", "status": 404, "kind": "", "expires_at": time.time() + 300},
            },
        )
        cache = LocalCache(self.path)
        self.assertIsNone(cache.get("npm:str"))
        self.assertIsNone(cache.get("npm:list"))
        self.assertIsNone(cache.get("npm:nonexpiry"))
        self.assertTrue(cache.get("npm:good").missing)

    def test_wrong_version_is_ignored(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump({"version": 999, "entries": {"npm:x": {"exists": True, "expires_at": time.time() + 300}}}, handle)
        self.assertIsNone(LocalCache(self.path).get("npm:x"))

    def test_saved_file_is_private(self):
        cache = LocalCache(self.path)
        cache.put("npm:express", RegistryResult(True, "", 200))
        self.assertTrue(cache.save())
        if os.name == "posix":
            mode = stat.S_IMODE(os.stat(self.path).st_mode)
            self.assertEqual(mode, 0o600)
            directory_mode = stat.S_IMODE(os.stat(os.path.dirname(self.path)).st_mode)
            self.assertEqual(directory_mode & 0o077, 0)

    def test_symlinked_cache_file_is_neither_read_nor_written(self):
        outside = os.path.join(self.folder, "outside.json")
        write_cache(outside, {"npm:express": {"exists": True, "reason": "planted", "status": 200, "kind": "", "expires_at": time.time() + 300}})
        with open(outside, "rb") as handle:
            before = handle.read()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        os.symlink(outside, self.path)

        cache = LocalCache(self.path)
        self.assertIsNone(cache.get("npm:express"))
        cache.put("npm:react", RegistryResult(True, "", 200))
        self.assertFalse(cache.save())
        with open(outside, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertFalse(cache.clear())

    def test_symlinked_cache_directory_is_refused(self):
        outside = os.path.join(self.folder, "elsewhere")
        os.makedirs(outside)
        os.symlink(outside, os.path.dirname(self.path))

        cache = LocalCache(self.path)
        cache.put("npm:express", RegistryResult(True, "", 200))
        self.assertFalse(cache.save())
        self.assertEqual(os.listdir(outside), [])

    def test_a_directory_in_place_of_the_file_is_refused(self):
        os.makedirs(self.path)
        cache = LocalCache(self.path)
        cache.put("npm:express", RegistryResult(True, "", 200))
        self.assertFalse(cache.save())

    def test_clear_removes_the_file(self):
        cache = LocalCache(self.path)
        cache.put("npm:express", RegistryResult(True, "", 200))
        cache.save()
        self.assertTrue(os.path.isfile(self.path))
        self.assertTrue(cache.clear())
        self.assertFalse(os.path.exists(self.path))
        self.assertFalse(cache.clear())

    def test_cache_file_path_can_be_overridden_by_environment(self):
        target = os.path.join(self.folder, "custom", "cache.json")
        with mock.patch.dict(os.environ, {"MOYA_CACHE_FILE": target}):
            self.assertEqual(default_cache_path(), os.path.abspath(target))
        with mock.patch.dict(os.environ, {"MOYA_CACHE_FILE": "", "XDG_CACHE_HOME": self.folder}):
            self.assertEqual(default_cache_path(), os.path.abspath(os.path.join(self.folder, "moya", "cache.json")))


class RegistryCacheIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_dir(self)
        self.path = os.path.join(self.folder, "moya", "cache.json")
        patcher = mock.patch("moya.registries.host_is_public", return_value=(True, ""))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_second_client_reads_from_disk_without_network(self):
        with mock.patch("moya.registries.open_url", return_value=FakeResponse(200)) as opened:
            first = RegistryClient(cache=LocalCache(self.path))
            self.assertTrue(first.npm("express").found)
            self.assertTrue(first.flush_cache())
        self.assertEqual(opened.call_count, 1)

        with mock.patch("moya.registries.open_url", side_effect=AssertionError("network used")) as again:
            second = RegistryClient(cache=LocalCache(self.path))
            self.assertTrue(second.npm("express").found)
            self.assertEqual(second.cache_hits, 1)
        self.assertEqual(again.call_count, 0)

    def test_unknown_is_asked_again_next_time(self):
        with mock.patch("moya.registries.open_url", side_effect=urllib.error.URLError("offline")):
            first = RegistryClient(cache=LocalCache(self.path))
            self.assertTrue(first.npm("express").unknown)
            first.flush_cache()
        with mock.patch("moya.registries.open_url", return_value=FakeResponse(200)) as again:
            second = RegistryClient(cache=LocalCache(self.path))
            self.assertTrue(second.npm("express").found)
        self.assertEqual(again.call_count, 1)

    def test_token_never_reaches_the_cache_file(self):
        token = "ghp_cache_supersecret"
        with mock.patch("moya.registries.open_url", return_value=FakeResponse(200)):
            client = RegistryClient(github_token=token, cache=LocalCache(self.path))
            client.github_repo("actions/checkout")
            client.flush_cache()
        with open(self.path, encoding="utf-8") as handle:
            raw = handle.read()
        self.assertNotIn(token, raw)
        self.assertIn("github:actions/checkout", raw)

    def test_redacted_error_is_not_written_for_a_success(self):
        # A 404 is decided and cached, and its reason carries no secret.
        with mock.patch("moya.registries.open_url", side_effect=urllib.error.HTTPError("https://example.test", 404, "no", None, None)):
            client = RegistryClient(github_token="ghp_secret", cache=LocalCache(self.path))
            self.assertTrue(client.github_repo("nobody/nothing").missing)
            client.flush_cache()
        with open(self.path, encoding="utf-8") as handle:
            self.assertNotIn("ghp_secret", handle.read())


class ParallelAndDedupeTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir(self)

    def _write(self, rel: str, body: str) -> None:
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(body)

    def test_duplicate_targets_are_asked_once(self):
        self._write("a/requirements.txt", "requests==2.31.0\nflask>=3\n")
        self._write("b/requirements.txt", "requests==2.31.0\nRequests\n\nnumpy==1.0\n")
        client = FakeClient(found=[("pypi", "requests"), ("pypi", "flask"), ("pypi", "numpy")])
        report = scan(self.root, kinds=("manifests",), client=client)
        self.assertEqual(sorted(client.calls), [("pypi", "flask"), ("pypi", "numpy"), ("pypi", "requests")])
        self.assertEqual(report.checked, 3)
        self.assertEqual(report.problems, [])

    def test_lookups_run_in_parallel(self):
        names = [f"pkg{i}" for i in range(8)]
        self._write("requirements.txt", "\n".join(names) + "\n")

        class SlowClient:
            def __init__(self):
                self.calls = []
                self.lock = threading.Lock()

            def pypi(self, name):
                time.sleep(0.15)
                with self.lock:
                    self.calls.append(name)
                return RegistryResult(True, "", 200)

        client = SlowClient()
        started = time.perf_counter()
        report = scan(self.root, kinds=("manifests",), jobs=8, client=client)
        elapsed = time.perf_counter() - started
        self.assertEqual(len(client.calls), 8)
        self.assertEqual(report.checked, 8)
        # Eight 0.15s lookups in parallel take about 0.15s, far less than 1.2s in a row.
        self.assertLess(elapsed, 0.15 * 8 * 0.6, f"lookups look sequential ({elapsed:.2f}s)")

    def test_output_order_is_deterministic_with_reverse_completion(self):
        self._write("a/requirements.txt", "alpha\nbravo\n")
        self._write("b/requirements.txt", "alpha\ncharlie\n")

        class UnevenClient:
            def pypi(self, name):
                time.sleep({"alpha": 0.09, "bravo": 0.03, "charlie": 0.0}.get(name, 0))
                return RegistryResult(False, "not found (PyPI)", 404)

        first = scan(self.root, kinds=("manifests",), jobs=4, client=UnevenClient())
        second = scan(self.root, kinds=("manifests",), jobs=1, client=UnevenClient())
        order = lambda report: [(f.target.path, f.target.line, f.target.name) for f in report.problems]
        self.assertEqual(order(first), order(second))
        self.assertEqual(order(first), sorted(order(first)))
        self.assertEqual(len(first.problems), 4)

    def test_scan_reports_cache_hits_between_runs(self):
        self._write("requirements.txt", "requests==2.31.0\nflask>=3\n")
        cache_path = os.path.join(self.root, "cache", "cache.json")
        with mock.patch("moya.registries.host_is_public", return_value=(True, "")), mock.patch(
            "moya.registries.open_url", return_value=FakeResponse(200)
        ):
            cold = RegistryClient(cache=LocalCache(cache_path))
            first = scan(self.root, kinds=("manifests",), client=cold)
            self.assertEqual(first.cache_hits, 0)
            warm = RegistryClient(cache=LocalCache(cache_path))
            second = scan(self.root, kinds=("manifests",), client=warm)
            self.assertEqual(second.cache_hits, 2)


class CliCacheFlagTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_dir(self)
        self.cache_path = os.path.join(self.folder, "cache.json")
        self.project = tempfile.mkdtemp(prefix="moya-cli-cache-")
        self.addCleanup(lambda: shutil.rmtree(self.project, ignore_errors=True))
        with open(os.path.join(self.project, "requirements.txt"), "w", encoding="utf-8") as handle:
            handle.write("requests==2.31.0\nflask>=3\n")

    def _run(self, argv, cache_path=None):
        buffer = io.StringIO()
        environment = {
            key: value
            for key, value in os.environ.items()
            if key not in ("GITHUB_STEP_SUMMARY", "MOYA_GITHUB_TOKEN", "GITHUB_TOKEN", "MOYA_NO_CACHE")
        }
        environment["MOYA_CACHE_FILE"] = cache_path or self.cache_path
        with mock.patch.dict(os.environ, environment, clear=True):
            with contextlib.redirect_stdout(buffer):
                code = main(argv)
        return code, buffer.getvalue()

    def test_warm_run_is_served_from_cache_and_says_so(self):
        with mock.patch("moya.registries.host_is_public", return_value=(True, "")), mock.patch(
            "moya.registries.open_url", return_value=FakeResponse(200)
        ) as opened:
            code, cold = self._run([self.project])
            self.assertEqual(code, 0, cold)
            self.assertEqual(opened.call_count, 2)
            self.assertNotIn("from cache", cold)
            cold_json = json.loads(self._run([self.project, "--json"])[1])
            self.assertEqual(cold_json["summary"]["cache_hits"], 2)
            self.assertIsInstance(cold_json["summary"]["elapsed_ms"], int)

            before = opened.call_count
            code, warm = self._run([self.project, "--lang", "ko"])
            self.assertEqual(code, 0, warm)
            self.assertEqual(opened.call_count, before)
            self.assertIn("캐시 적중 2건", warm)

    def test_no_cache_bypasses_and_refreshes(self):
        with mock.patch("moya.registries.host_is_public", return_value=(True, "")), mock.patch(
            "moya.registries.open_url", return_value=FakeResponse(200)
        ) as opened:
            self._run([self.project])
            before = opened.call_count
            code, output = self._run([self.project, "--no-cache", "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(output)
            self.assertEqual(payload["summary"]["cache_hits"], 0)
            self.assertEqual(opened.call_count, before + 2)

    def test_clear_cache_removes_the_file_first(self):
        with mock.patch("moya.registries.host_is_public", return_value=(True, "")), mock.patch(
            "moya.registries.open_url", return_value=FakeResponse(200)
        ) as opened:
            self._run([self.project])
            self.assertTrue(os.path.isfile(self.cache_path))
            before = opened.call_count
            code, output = self._run([self.project, "--clear-cache", "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(output)
            self.assertEqual(payload["summary"]["cache_hits"], 0)
            self.assertEqual(opened.call_count, before + 2)
            self.assertTrue(os.path.isfile(self.cache_path))

    def test_no_cache_environment_variable(self):
        with mock.patch("moya.registries.host_is_public", return_value=(True, "")), mock.patch(
            "moya.registries.open_url", return_value=FakeResponse(200)
        ) as opened:
            self._run([self.project])
            buffer = io.StringIO()
            environment = {
                key: value
                for key, value in os.environ.items()
                if key not in ("GITHUB_STEP_SUMMARY", "MOYA_GITHUB_TOKEN", "GITHUB_TOKEN")
            }
            environment["MOYA_CACHE_FILE"] = self.cache_path
            environment["MOYA_NO_CACHE"] = "1"
            before = opened.call_count
            with mock.patch.dict(os.environ, environment, clear=True):
                with contextlib.redirect_stdout(buffer):
                    main([self.project, "--json"])
            payload = json.loads(buffer.getvalue())
            self.assertEqual(payload["summary"]["cache_hits"], 0)
            self.assertEqual(opened.call_count, before + 2)

    def test_symlinked_cache_is_not_touched_by_cli(self):
        outside = os.path.join(self.folder, "outside.json")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write("do not touch")
        os.symlink(outside, self.cache_path)
        with mock.patch("moya.registries.host_is_public", return_value=(True, "")), mock.patch(
            "moya.registries.open_url", return_value=FakeResponse(200)
        ):
            code, _output = self._run([self.project, "--json"])
        self.assertEqual(code, 0)
        with open(outside, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "do not touch")


class MetaCacheTests(unittest.TestCase):
    """The trap metadata rides along in the cache without ever being trusted."""

    def setUp(self):
        self.folder = temp_dir(self)
        self.path = os.path.join(self.folder, "moya", "cache.json")

    def test_trap_metadata_round_trips(self):
        meta = PackageMeta(created_days=6, releases=2, has_repo=False, has_homepage=True, hooks=("postinstall",), latest="1.0.1")
        cache = LocalCache(self.path)
        self.assertTrue(cache.put("npm-meta:thing", RegistryResult(True, "", 200, "", meta)))
        self.assertTrue(cache.save())

        again = LocalCache(self.path).get("npm-meta:thing")
        self.assertIsNotNone(again)
        self.assertEqual(again.meta, meta)

    def test_a_broken_metadata_block_loses_the_metadata_not_the_answer(self):
        write_cache(
            self.path,
            {
                "npm-meta:thing": {
                    "exists": True,
                    "reason": "",
                    "status": 200,
                    "kind": "",
                    "meta": {"created_days": "soon", "hooks": "postinstall"},
                    "expires_at": time.time() + 300,
                }
            },
        )
        result = LocalCache(self.path).get("npm-meta:thing")
        self.assertTrue(result.found)
        self.assertEqual(result.meta, PackageMeta())

    def test_a_meta_value_that_is_not_a_dict_is_ignored(self):
        write_cache(
            self.path,
            {
                "pypi-meta:thing": {
                    "exists": False,
                    "reason": "not found",
                    "status": 404,
                    "kind": "",
                    "meta": ["not", "a", "dict"],
                    "expires_at": time.time() + 300,
                }
            },
        )
        result = LocalCache(self.path).get("pypi-meta:thing")
        self.assertTrue(result.missing)
        self.assertIsNone(result.meta)

    def test_a_version_one_cache_file_is_simply_ignored(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(
                {"version": 1, "entries": {"npm:express": {"exists": True, "expires_at": time.time() + 300}}},
                handle,
            )
        self.assertIsNone(LocalCache(self.path).get("npm:express"))


if __name__ == "__main__":
    unittest.main()
