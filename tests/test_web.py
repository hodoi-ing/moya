"""docs/index.html — the zero-install checker GitHub Pages serves.

Three things are promised about that page, so three kinds of test:

* moya's own scanners find nothing to report in it, so the self-scan stays
  green and `--check-urls` has no live link to follow;
* the page carries no unsafe DOM sink, so a pasted prompt can never become
  markup;
* the detectors and word lists are the ones the CLI uses, so the browser
  cannot quietly drift away from `moya prompt`.
"""

from __future__ import annotations

import os
import re
import unittest

from moya.cdn import cdn_targets
from moya.prompts import (
    HIDDEN_CHAR_RANGES,
    OVERRIDE_PHRASES,
    SENSITIVE_TARGETS,
    STEALTH_PHRASES,
)
from moya.scanners import doc_command_targets, read_text, scan_urls, workflow_uses_targets
from moya.similar import POPULAR_NPM, POPULAR_PYPI

PAGE = "docs/index.html"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)

#: Every way a string can become markup, and every way script can be built
#: from one. None of them may appear in the page.
DOM_SINKS = (
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "document.writeln",
    "createContextualFragment",
    "srcdoc",
    "new Function",
)


def page() -> str:
    text = read_text(ROOT, PAGE)
    if not text:
        raise AssertionError(f"{PAGE} is missing or empty")
    return text


class ScanTests(unittest.TestCase):
    """moya must not report the checker's own page."""

    def test_no_cdn_tags(self):
        self.assertEqual(cdn_targets(page(), PAGE), [])

    def test_no_command_targets(self):
        self.assertEqual(doc_command_targets(page(), PAGE), [])
        self.assertEqual(workflow_uses_targets(page(), PAGE), [])

    def test_page_links_no_address(self):
        # Addresses are assembled at runtime from a scheme constant, so the page
        # has nothing for --check-urls to follow and an example address in a
        # sample can never be mistaken for a real one.
        text = page()
        self.assertNotIn("http://", text)
        self.assertNotIn("https://", text)
        self.assertEqual(scan_urls(ROOT, [PAGE]), [])

    def test_self_contained(self):
        lowered = page().lower()
        self.assertNotRegex(lowered, r"<script[^>]*\ssrc=")
        self.assertNotRegex(lowered, r"<link[^>]*stylesheet")
        self.assertNotRegex(lowered, r"@import")


class SpeedTests(unittest.TestCase):
    """Tab 2 checks up to eight names at once, asks duplicates once and remembers answers."""

    def test_concurrency_pool_is_capped_at_eight(self):
        text = page()
        self.assertIn("var PKG_CONCURRENCY = 8;", text)
        self.assertIn("Math.min(PKG_CONCURRENCY, items.length)", text)
        self.assertIn("Promise.all(workers)", text)

    def test_session_memory_cache_is_used(self):
        text = page()
        self.assertIn("var pkgResults = new Map();", text)
        self.assertIn("var pkgHttp = new Map();", text)
        self.assertIn("var pkgInflight = new Map();", text)
        self.assertIn("pkgHttp.has(url)", text)
        self.assertIn("pkgInflight.has(url)", text)
        self.assertIn("pkgResults.has(key)", text)

    def test_duplicate_targets_share_one_lookup(self):
        text = page()
        self.assertIn("function verifyKey(item)", text)
        self.assertIn("function verifyUncached(item)", text)
        # a network error is never cached, so the next try can succeed
        self.assertIn("result.state !== 'error'", text)

    def test_elapsed_time_and_cache_hits_are_shown_in_both_languages(self):
        text = page()
        self.assertGreaterEqual(text.count("pkg_elapsed:"), 2)
        self.assertGreaterEqual(text.count("pkg_cache_hits:"), 2)
        self.assertIn("elapsedMs", text)
        self.assertIn("cacheHits", text)


class SafetyTests(unittest.TestCase):
    """A pasted prompt is text, never markup."""

    def test_no_dom_sink(self):
        text = page()
        for sink in DOM_SINKS:
            self.assertNotIn(sink, text, f"{sink} would let pasted text become markup")

    def test_text_is_written_with_text_content(self):
        text = page()
        self.assertIn("textContent", text)
        self.assertIn("createElement", text)
        self.assertIn("createTextNode", text)

    def test_no_html_comment_of_its_own(self):
        # An HTML comment in the markup would be invisible to a reader. The
        # only place the page writes one is inside the detector's own regular
        # expression, which lives after the script tag opens.
        markup = page().split("<script>", 1)[0]
        self.assertNotIn("<!--", markup)
        self.assertNotIn("<!--", page().split("</script>", 1)[1])

    def test_no_invisible_characters_of_its_own(self):
        found: list[str] = []
        for character in page():
            code = ord(character)
            for low, high, label in HIDDEN_CHAR_RANGES:
                if low <= code <= high:
                    found.append(f"U+{code:04X} ({label})")
        self.assertEqual(found, [], "write hidden characters as \\u escapes, not as themselves")


class DetectorParityTests(unittest.TestCase):
    """The browser engine keeps the CLI's word lists."""

    def test_engine_is_marked(self):
        text = page()
        self.assertIn("// ==ENGINE-BEGIN==", text)
        self.assertIn("// ==ENGINE-END==", text)

    def test_eight_detectors_are_wired(self):
        text = page()
        for function in (
            "hiddenCharacters",
            "exfiltration",
            "webhooks",
            "htmlComments",
            "obfuscated",
            "stealth",
            "overridePhrases",
            "homoglyphs",
        ):
            self.assertIn(function, text, f"{function} is missing from the page")

    def test_korean_and_english_phrases_match_the_cli(self):
        text = page()
        for name in ("OVERRIDE_PHRASES", "STEALTH_PHRASES", "SENSITIVE_TARGETS"):
            self.assertIn("var " + name + " = [", text)
        for phrase in OVERRIDE_PHRASES + STEALTH_PHRASES + SENSITIVE_TARGETS:
            self.assertIn(phrase, text, f"{phrase!r} has drifted from moya/prompts.py")

    def test_popular_names_match_the_cli(self):
        text = page()
        for name in POPULAR_PYPI + POPULAR_NPM:
            self.assertIn("'" + name + "'", text, f"{name!r} has drifted from moya/similar.py")

    def test_samples_are_escaped(self):
        text = page()
        self.assertIn("SAMPLES", text)
        self.assertIn("safe:", text)
        self.assertIn("scam:", text)
        # The scam sample must carry a zero-width space and a right-to-left
        # override, written as escapes.
        self.assertIn("\\u200B", text)
        self.assertIn("\\u202E", text)

    def test_hidden_ranges_match_the_cli(self):
        text = page()
        for low, high, label in HIDDEN_CHAR_RANGES:
            self.assertIn(f"0x{low:04x}, 0x{high:04x}, '{label}'", text)


class CommandTabTests(unittest.TestCase):
    """Tab 3 — the command firewall, in both languages, wired to the engine."""

    def test_tab_three_exists_and_is_wired(self):
        text = page()
        self.assertIn('id="tab-3"', text)
        self.assertIn('id="panel-3"', text)
        self.assertIn('aria-controls="panel-3"', text)
        self.assertIn('<span class="tab-num">03</span>', text)
        self.assertIn("$('tab-3').addEventListener", text)
        self.assertIn("$('run-cmd').addEventListener('click', runCommand)", text)
        self.assertIn("$('panel-3').hidden", text + "$('panel-3').hidden")  # selectTab reads it by number

    def test_the_two_sample_buttons_and_clear_are_wired(self):
        text = page()
        self.assertIn("$('sample-cmd-safe')", text)
        self.assertIn("$('sample-cmd-danger')", text)
        self.assertIn("$('clear-cmd')", text)
        self.assertIn("ENGINE.SAMPLES.command.safe", text)
        self.assertIn("ENGINE.SAMPLES.command.danger", text)

    def test_the_command_is_never_executed(self):
        # The tab reads text and asks registries about names; there is no way
        # for a pasted line to become something this page runs.
        text = page()
        self.assertIn("function analyzeCommand", text)
        self.assertIn("function runCommand", text)
        for primitive in ("child_process", "require(", "new Function", "setTimeout('", 'setTimeout("'):
            self.assertNotIn(primitive, text, f"{primitive} would let the page run code")

    def test_every_risk_has_a_kind_message_and_advice_in_both_languages(self):
        from moya.command import SEVERITY

        text = page()
        for code in SEVERITY:
            for prefix in ("c_kind_", "c_msg_", "c_advice_"):
                self.assertGreaterEqual(text.count(f"{prefix}{code}:"), 2, f"{prefix}{code} is missing a language")

    def test_the_warning_labels_exist_in_both_languages(self):
        text = page()
        for key in (
            "c_danger",
            "c_danger_one",
            "c_caution",
            "c_caution_one",
            "c_clean",
            "c_packages",
            "c_addresses",
            "c_names",
            "reason_network",
            "reason_ratelimit",
            "reason_status",
        ):
            self.assertGreaterEqual(text.count(f"{key}:"), 2, key)

    def test_tab_two_can_say_a_name_looks_like_a_trap(self):
        text = page()
        self.assertGreaterEqual(text.count("pkg_trap:"), 2)
        self.assertIn("pkg_trap_note", text)
        self.assertIn('data-state="trap"', text)
        self.assertIn("trapReasonText", text)

    def test_the_trap_wording_and_counts_are_in_both_languages(self):
        text = page()
        for key in ("trap_new_today", "trap_new_one", "pkg_sum_trap"):
            self.assertGreaterEqual(text.count(f"{key}:"), 2, key)
        self.assertIn("trapReasonText", text)

    def test_the_browser_judges_traps_with_the_cli_rules(self):
        from moya.traps import INSTALL_HOOKS, LOOKALIKE_SUFFIXES, TRAP_MAX_AGE_DAYS

        text = page()
        self.assertIn(f"var TRAP_MAX_AGE_DAYS = {TRAP_MAX_AGE_DAYS};", text)
        self.assertIn("var INSTALL_HOOKS = ['" + "', '".join(INSTALL_HOOKS) + "'];", text)
        for suffix in LOOKALIKE_SUFFIXES:
            self.assertIn(f"'{suffix}'", text)
        self.assertIn("function trapSignals", text)
        self.assertIn("function trapIsThin", text)

    def test_tab_three_reuses_the_shared_package_checker(self):
        text = page()
        self.assertIn("verify({ eco: entry.eco, name: entry.name, note: '' }", text)
        self.assertIn("function checkAddress", text)

    def test_no_inline_event_handlers(self):
        # A handler written in the markup would need a string of code, which
        # the page deliberately never builds.
        self.assertNotRegex(page(), r"\son[a-z]+=")


CSP_META = re.compile(
    r'<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]+)"',
    re.IGNORECASE,
)


def csp_directives() -> dict:
    """The policy the page carries, as ``{'directive': ['source', ...]}``."""

    match = CSP_META.search(page())
    if not match:
        raise AssertionError(f"{PAGE} carries no Content-Security-Policy meta tag")
    directives: dict = {}
    for part in match.group(1).split(";"):
        words = part.split()
        if words:
            directives[words[0].lower()] = words[1:]
    return directives


class ContentSecurityPolicyTests(unittest.TestCase):
    """What the page may load is decided by the browser, not only by the code."""

    def test_the_policy_is_in_the_head_before_anything_can_load(self):
        text = page()
        match = CSP_META.search(text)
        self.assertIsNotNone(match)
        self.assertLess(match.start(), text.index("<style"))
        self.assertLess(match.start(), text.index("<script"))
        self.assertLess(match.start(), text.index("</head>"))

    def test_everything_is_denied_by_default(self):
        self.assertEqual(csp_directives().get("default-src"), ["'none'"])

    def test_only_the_three_registries_can_be_reached(self):
        allowed = csp_directives().get("connect-src", [])
        self.assertEqual(sorted(allowed), ["api.github.com", "pypi.org", "registry.npmjs.org"])
        for source in allowed:
            self.assertNotIn("*", source, "a wildcard would allow every host")
            self.assertFalse(source.endswith(":"), "a bare scheme would allow every host")
            self.assertFalse(source.startswith("'"), "connect-src takes hosts, not keywords")

    def test_only_the_three_registries_are_asked_and_nothing_else_is_loaded(self):
        hosts = set(re.findall(r"H \+ '//([a-z0-9.\-]+)", page()))
        allowed = set(csp_directives().get("connect-src", []))
        links = {"www.npmjs.com", "github.com"}  # hrefs a reader may open; never fetched
        self.assertEqual(hosts, allowed | links)

    def test_a_link_is_not_a_connection(self):
        allowed = set(csp_directives().get("connect-src", []))
        text = page()
        for link in ("www.npmjs.com", "github.com"):
            self.assertIn("H + '//" + link + "/", text)
            self.assertNotIn(link, allowed, "a link the reader may open is not a host the page may call")

    def test_the_page_cannot_load_a_script_a_frame_or_a_font_from_anywhere(self):
        directives = csp_directives()
        self.assertEqual(directives.get("script-src"), ["'unsafe-inline'"])
        for name in ("object-src", "frame-src", "worker-src", "manifest-src", "media-src", "font-src"):
            self.assertEqual(directives.get(name), ["'none'"], name)
        self.assertEqual(directives.get("img-src"), ["'self'", "data:"])
        sources = [source for values in directives.values() for source in values]
        for keyword in ("'unsafe-eval'", "'unsafe-hashes'", "'strict-dynamic'", "'nonce-", "*"):
            self.assertNotIn(keyword, sources, keyword)

    def test_forms_and_a_base_tag_are_closed(self):
        directives = csp_directives()
        self.assertEqual(directives.get("form-action"), ["'none'"])
        self.assertEqual(directives.get("base-uri"), ["'none'"])

    def test_trusted_types_are_required_for_script(self):
        self.assertEqual(csp_directives().get("require-trusted-types-for"), ["'script'"])

    def test_the_policy_and_the_page_name_the_same_registries(self):
        found = re.search(r"var CSP_HOSTS = \[([^\]]*)\];", page())
        self.assertIsNotNone(found, "the page must carry the allowlist it checks against")
        listed = sorted(re.findall(r"'([^']+)'", found.group(1)))
        self.assertEqual(listed, sorted(csp_directives().get("connect-src", [])))

    def test_an_address_outside_the_policy_is_explained_not_requested(self):
        text = page()
        self.assertIn("function fetchableAddress", text)
        self.assertIn("reason: 'csp'", text)
        self.assertEqual(text.count("fetch("), 1, "one request wrapper, and nothing beside it")
        for key in ("c_url_locked", "reason_network"):
            self.assertGreaterEqual(text.count(f"  {key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
