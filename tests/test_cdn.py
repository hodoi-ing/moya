"""Front-end CDN script and stylesheet scans."""

from __future__ import annotations

import unittest

from moya.cdn import CDN_HOSTS, cdn_host, cdn_package, cdn_targets, normalise_url, scan_cdn

from helpers import fixture

PAGE = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" />
    <link rel="icon" href="/favicon.ico" />
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <script src="https://cdn.jsdelivr.net/npm/htmx.org@1.9.10/dist/htmx.min.js" defer></script>
  </head>
  <body>
    <script src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
    <script src="//esm.sh/vue@3"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/jquery/3.7.1/jquery.min.js"></script>
    <script src="./app.js"></script>
    <script src="https://example.com/not-a-cdn.js"></script>
    <script src="/local/thing.js"></script>
  </body>
</html>
"""


class HostTests(unittest.TestCase):
    def test_known_cdns(self):
        for host in CDN_HOSTS:
            self.assertEqual(cdn_host(f"https://{host}/npm/x@1/x.js"), host)

    def test_everything_else_is_ignored(self):
        for address in (
            "https://example.com/x.js",
            "https://cdn.jsdelivr.net.example.com/x.js",
            "/local/x.js",
            "./x.js",
            "",
        ):
            self.assertEqual(cdn_host(address), "", address)

    def test_protocol_relative_url_is_upgraded(self):
        self.assertEqual(normalise_url("//unpkg.com/react@18"), "https://unpkg.com/react@18")
        self.assertEqual(normalise_url("https://unpkg.com/react@18"), "https://unpkg.com/react@18")


class TargetTests(unittest.TestCase):
    def setUp(self):
        self.targets = cdn_targets(PAGE, "index.html")
        self.urls = [target.name for target in self.targets]

    def test_finds_every_cdn_tag(self):
        self.assertEqual(
            self.urls,
            [
                "https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css",
                "https://cdn.jsdelivr.net/npm/htmx.org@1.9.10/dist/htmx.min.js",
                "https://unpkg.com/react@18/umd/react.production.min.js",
                "https://esm.sh/vue@3",
                "https://cdnjs.cloudflare.com/ajax/libs/jquery/3.7.1/jquery.min.js",
            ],
        )

    def test_line_numbers_and_kinds(self):
        by_url = {target.name: target for target in self.targets}
        bootstrap = by_url["https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"]
        self.assertEqual(bootstrap.line, 5)
        self.assertEqual(bootstrap.kind, "cdn-style")
        self.assertEqual(bootstrap.ecosystem, "cdn")
        htmx = by_url["https://cdn.jsdelivr.net/npm/htmx.org@1.9.10/dist/htmx.min.js"]
        self.assertEqual(htmx.line, 8)
        self.assertEqual(htmx.kind, "cdn-script")

    def test_local_and_foreign_scripts_are_skipped(self):
        self.assertNotIn("./app.js", self.urls)
        self.assertNotIn("https://example.com/not-a-cdn.js", self.urls)
        self.assertNotIn("/local/thing.js", self.urls)

    def test_a_document_loaded_as_html_is_deduplicated(self):
        page = '<script src="https://unpkg.com/x@1/a.js"></script>' * 2
        self.assertEqual(len(cdn_targets(page, "index.html")), 1)  # same line, one entry
        page = '<script src="https://unpkg.com/x@1/a.js"></script>\n' * 2
        self.assertEqual(len(cdn_targets(page, "index.html")), 2)  # different lines stay

    def test_only_html_files_are_read(self):
        targets = scan_cdn(fixture("broken"), ["index.html", "README.md", "app.py"])
        self.assertEqual(len(targets), 2)


class PackageTests(unittest.TestCase):
    def test_jsdelivr_npm(self):
        self.assertEqual(
            cdn_package("https://cdn.jsdelivr.net/npm/react@18.2.0/umd/react.production.min.js"),
            ("npm", "react"),
        )

    def test_jsdelivr_scoped(self):
        self.assertEqual(
            cdn_package("https://cdn.jsdelivr.net/npm/@popperjs/core@2.11.8/dist/umd/popper.min.js"),
            ("npm", "@popperjs/core"),
        )

    def test_jsdelivr_github_is_not_an_npm_name(self):
        self.assertIsNone(cdn_package("https://cdn.jsdelivr.net/gh/jquery/jquery@3.7.1/dist/jquery.min.js"))

    def test_unpkg_and_esm(self):
        self.assertEqual(cdn_package("https://unpkg.com/react@18/umd/react.js"), ("npm", "react"))
        self.assertEqual(cdn_package("https://esm.sh/vue@3"), ("npm", "vue"))

    def test_cdnjs_is_left_alone(self):
        self.assertIsNone(cdn_package("https://cdnjs.cloudflare.com/ajax/libs/jquery/3.7.1/jquery.min.js"))


if __name__ == "__main__":
    unittest.main()
