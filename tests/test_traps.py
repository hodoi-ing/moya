"""Trap signals — a package that exists but is not the one you meant.

Every case here is metadata in, verdict out. No network: the point of the
design is that the judgement is separable and can be argued with.
"""

from __future__ import annotations

import unittest

from moya.registries import npm_meta_from, pypi_meta_from
from moya.traps import (
    INSTALL_HOOKS,
    MAX_AGE_DAYS,
    TRAP_MAX_AGE_DAYS,
    PackageMeta,
    assess,
    is_verified_popular,
)


def old_healthy(**overrides) -> PackageMeta:
    """What a normal, long-lived library looks like."""

    base = dict(
        created_days=900,
        releases=40,
        has_repo=True,
        has_homepage=True,
        hooks=(),
        deprecated=False,
        latest="2.1.0",
        description="a real library",
    )
    base.update(overrides)
    return PackageMeta(**base)


def fresh_thin(**overrides) -> PackageMeta:
    base = dict(created_days=5, releases=1, has_repo=False, has_homepage=False, latest="1.0.0")
    base.update(overrides)
    return PackageMeta(**base)


class SignalTests(unittest.TestCase):
    def test_a_normal_library_is_safe(self):
        verdict = assess("some-real-thing", "npm", old_healthy())
        self.assertFalse(verdict.suspect)
        self.assertEqual(verdict.codes, ())

    def test_a_brand_new_package_is_suspect(self):
        verdict = assess("some-real-thing", "npm", fresh_thin(created_days=5))
        self.assertTrue(verdict.suspect)
        self.assertIn("new", verdict.codes)
        signal = next(item for item in verdict.signals if item.code == "new")
        self.assertEqual(signal.detail, "5")

    def test_thirty_days_is_still_new_and_thirty_one_is_not(self):
        self.assertIn("new", assess("x-thing", "npm", fresh_thin(created_days=TRAP_MAX_AGE_DAYS)).codes)
        self.assertNotIn("new", assess("x-thing", "npm", fresh_thin(created_days=TRAP_MAX_AGE_DAYS + 1)).codes)

    def test_one_release_without_links_is_sparse(self):
        verdict = assess("x-thing", "npm", old_healthy(releases=1, has_repo=False, has_homepage=False))
        self.assertIn("sparse", verdict.codes)

    def test_a_single_release_with_a_repository_is_not_sparse(self):
        verdict = assess("x-thing", "npm", old_healthy(releases=1, has_repo=True, has_homepage=False))
        self.assertNotIn("sparse", verdict.codes)

    def test_install_hooks_are_a_signal(self):
        verdict = assess("x-thing", "npm", old_healthy(hooks=("postinstall",)))
        self.assertIn("hooks", verdict.codes)
        signal = next(item for item in verdict.signals if item.code == "hooks")
        self.assertEqual(signal.detail, "postinstall")

    def test_missing_metadata_is_never_an_accusation(self):
        self.assertFalse(assess("x-thing", "npm", None).suspect)
        self.assertFalse(assess("x-thing", "pypi", PackageMeta()).suspect)

    def test_a_parked_name_is_a_signal(self):
        verdict = assess("some-name", "npm", old_healthy(latest="0.0.1-security"))
        self.assertIn("placeholder", verdict.codes)

    def test_every_hook_name_is_a_real_lifecycle_script(self):
        self.assertEqual(INSTALL_HOOKS, ("preinstall", "install", "postinstall"))


class PopularExceptionTests(unittest.TestCase):
    def test_a_verified_popular_name_is_never_blocked(self):
        for name, ecosystem in (("sharp", "npm"), ("esbuild", "npm"), ("playwright", "pypi"), ("requests", "pypi")):
            self.assertTrue(is_verified_popular(name, ecosystem), name)
            verdict = assess(name, ecosystem, fresh_thin(hooks=("postinstall",), created_days=0))
            self.assertFalse(verdict.suspect, name)

    def test_a_popular_packages_hook_is_kept_as_a_note(self):
        verdict = assess("sharp", "npm", old_healthy(hooks=("install",)))
        self.assertFalse(verdict.suspect)
        self.assertIn("hooks", [note.code for note in verdict.notes])

    def test_a_deprecated_popular_package_is_a_note_not_a_block(self):
        verdict = assess("lodash", "npm", old_healthy(deprecated=True))
        self.assertFalse(verdict.suspect)
        self.assertIn("deprecated", [note.code for note in verdict.notes])

    def test_case_does_not_matter(self):
        self.assertTrue(is_verified_popular("Express", "npm"))
        self.assertFalse(assess("Express", "npm", fresh_thin()).suspect)


class LookalikeTests(unittest.TestCase):
    def test_a_suffix_on_a_popular_name_with_thin_metadata_is_suspect(self):
        for name in ("requests-ai", "openai-helper", "react-utils", "axios-wrapper", "flask-gpt"):
            verdict = assess(name, "pypi" if name.startswith(("requests", "flask")) else "npm", fresh_thin())
            self.assertIn("lookalike", verdict.codes, name)

    def test_a_typo_distance_copy_is_suspect(self):
        verdict = assess("reqeusts", "pypi", fresh_thin())
        self.assertIn("lookalike", verdict.codes)
        signal = next(item for item in verdict.signals if item.code == "lookalike")
        self.assertEqual(signal.detail, "requests")

    def test_a_lookalike_with_a_real_repository_is_left_alone(self):
        # Rich metadata means a real project that happens to have a dull name.
        verdict = assess("requests-ai", "pypi", old_healthy())
        self.assertNotIn("lookalike", verdict.codes)

    def test_a_name_on_the_popular_list_is_not_its_own_copy(self):
        verdict = assess("express", "npm", fresh_thin())
        self.assertNotIn("lookalike", verdict.codes)

    def test_an_unrelated_new_name_is_not_a_lookalike(self):
        verdict = assess("qwertyuiop", "npm", fresh_thin())
        self.assertNotIn("lookalike", verdict.codes)


class ReasonTextTests(unittest.TestCase):
    """The reason a reader sees says "today", not "0 days ago"."""

    def test_a_zero_day_old_package_says_today(self):
        from moya.messages import trap_message
        from moya.traps import TrapSignal

        signal = TrapSignal("new", "0")
        self.assertEqual(trap_message("en", signal), "first published today")
        self.assertEqual(trap_message("ko", signal), "오늘 처음 올라옴")

    def test_one_day_and_many_days_read_correctly(self):
        from moya.messages import trap_message
        from moya.traps import TrapSignal

        self.assertEqual(trap_message("en", TrapSignal("new", "1")), "first published 1 day ago")
        self.assertEqual(trap_message("en", TrapSignal("new", "9")), "first published 9 days ago")
        self.assertEqual(trap_message("ko", TrapSignal("new", "9")), "9일 전에 처음 올라옴")

    def test_every_signal_has_a_message_in_both_languages(self):
        from moya.messages import trap_message
        from moya.traps import TrapSignal

        for code, detail in (("sparse", ""), ("hooks", "postinstall"), ("lookalike", "-ai"), ("placeholder", "0.0.1-security"), ("deprecated", "")):
            for lang in ("en", "ko"):
                message = trap_message(lang, TrapSignal(code, detail))
                self.assertTrue(message and not message.startswith("trap_"), f"{code}/{lang}: {message}")


class PackageMetaTests(unittest.TestCase):
    def test_round_trip_through_the_cache_form(self):
        meta = PackageMeta(created_days=12, releases=3, has_repo=True, has_homepage=False, hooks=("install",), latest="0.1.0", description="d")
        again = PackageMeta.from_dict(meta.to_dict())
        self.assertEqual(again, meta)

    def test_the_cache_form_is_json_safe(self):
        import json

        meta = PackageMeta(created_days=1, releases=1, hooks=("postinstall",))
        json.dumps(meta.to_dict())
        self.assertEqual(PackageMeta.from_dict(meta.to_dict()).hooks, ("postinstall",))

    def test_bad_cache_values_are_refused_not_trusted(self):
        self.assertIsNone(PackageMeta.from_dict("not a dict"))
        self.assertIsNone(PackageMeta.from_dict(None))
        cleaned = PackageMeta.from_dict(
            {
                "created_days": "soon",
                "releases": True,
                "has_repo": "yes",
                "has_homepage": 1,
                "hooks": ["postinstall", "run-everything", 3],
                "latest": 7,
            }
        )
        self.assertIsNotNone(cleaned)
        self.assertIsNone(cleaned.created_days)
        self.assertIsNone(cleaned.releases)
        self.assertIsNone(cleaned.has_repo)
        self.assertIsNone(cleaned.has_homepage)
        self.assertEqual(cleaned.hooks, ("postinstall",))
        self.assertEqual(cleaned.latest, "")

    def test_absurd_numbers_are_clamped(self):
        cleaned = PackageMeta.from_dict({"created_days": -5, "releases": 10**9})
        self.assertEqual(cleaned.created_days, 0)
        self.assertEqual(cleaned.releases, 100_000)
        self.assertEqual(PackageMeta.from_dict({"created_days": 10**9}).created_days, MAX_AGE_DAYS)


class NpmDocumentTests(unittest.TestCase):
    def packument(self, **overrides) -> dict:
        document = {
            "name": "thing",
            "dist-tags": {"latest": "1.2.3"},
            "versions": {
                "1.0.0": {"version": "1.0.0"},
                "1.2.3": {
                    "version": "1.2.3",
                    "description": "a thing",
                    "repository": {"type": "git", "url": "git+https://github.com/a/thing.git"},
                    "scripts": {"test": "jest", "postinstall": "node install.js"},
                },
            },
            "time": {"created": "2026-12-13T00:00:00.000Z", "modified": "2026-12-17T00:00:00.000Z"},
        }
        document.update(overrides)
        return document

    def test_created_releases_links_and_hooks_are_read(self):
        meta = npm_meta_from(self.packument())
        self.assertIsNotNone(meta.created_days)
        self.assertLessEqual(meta.created_days, MAX_AGE_DAYS)
        self.assertEqual(meta.releases, 2)
        self.assertTrue(meta.has_repo)
        self.assertEqual(meta.hooks, ("postinstall",))
        self.assertEqual(meta.latest, "1.2.3")
        self.assertEqual(meta.description, "a thing")

    def test_the_latest_manifest_alone_still_gives_hooks_and_links(self):
        meta = npm_meta_from(
            {"version": "2.0.0", "scripts": {"preinstall": "node a.js"}, "homepage": "https://a.dev"}
        )
        self.assertIsNone(meta.created_days)
        self.assertIsNone(meta.releases)
        self.assertEqual(meta.hooks, ("preinstall",))
        self.assertTrue(meta.has_homepage)

    def test_a_packument_without_time_is_unknown_not_new(self):
        document = self.packument()
        del document["time"]
        meta = npm_meta_from(document)
        self.assertIsNone(meta.created_days)
        self.assertNotIn("new", assess("thing", "npm", meta).codes)

    def test_nonsense_input_does_not_raise(self):
        self.assertEqual(npm_meta_from({}).hooks, ())


class PypiDocumentTests(unittest.TestCase):
    def document(self, **overrides) -> dict:
        document = {
            "info": {
                "version": "0.3.0",
                "summary": "left pad",
                "home_page": "",
                "project_urls": {"Homepage": "https://example.org", "Source": "https://github.com/a/left"},
            },
            "releases": {
                "0.1.0": [{"upload_time_iso_8601": "2026-12-14T09:00:00Z"}],
                "0.3.0": [{"upload_time_iso_8601": "2026-12-16T09:00:00Z"}],
            },
        }
        document.update(overrides)
        return document

    def test_the_first_upload_is_found_and_the_count_is_real(self):
        meta = pypi_meta_from(self.document())
        self.assertIsNotNone(meta.created_days)
        self.assertLessEqual(meta.created_days, MAX_AGE_DAYS)
        self.assertEqual(meta.releases, 2)
        self.assertTrue(meta.has_repo)
        self.assertTrue(meta.has_homepage)
        self.assertEqual(meta.latest, "0.3.0")

    def test_pypi_never_reports_install_hooks(self):
        self.assertEqual(pypi_meta_from(self.document()).hooks, ())

    def test_no_project_urls_at_all_is_reported_as_no_links(self):
        meta = pypi_meta_from({"info": {"version": "1.0"}, "releases": {"1.0": [{"upload_time_iso_8601": "2024-01-01T00:00:00Z"}]}})
        self.assertFalse(meta.has_repo)
        self.assertFalse(meta.has_homepage)

    def test_a_truncated_document_is_no_metadata(self):
        self.assertFalse(assess("thing", "pypi", None).suspect)


if __name__ == "__main__":
    unittest.main()
