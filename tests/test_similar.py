"""Typosquatting hints — the "did you mean …?" engine."""

from __future__ import annotations

import unittest

from moya.messages import suggestion_message
from moya.similar import POPULAR, POPULAR_NPM, POPULAR_PYPI, osa_distance, similar_names, suggest


class DistanceTests(unittest.TestCase):
    def test_identical(self):
        self.assertEqual(osa_distance("requests", "requests"), 0)

    def test_insertion_deletion_substitution(self):
        self.assertEqual(osa_distance("requests", "reqests"), 1)
        self.assertEqual(osa_distance("", "abc"), 3)
        self.assertEqual(osa_distance("abc", ""), 3)
        self.assertEqual(osa_distance("cat", "dog"), 3)

    def test_neighbouring_swap_counts_as_one(self):
        self.assertEqual(osa_distance("reqeusts", "requests"), 1)
        self.assertEqual(osa_distance("lodaash", "lodash"), 1)


class SuggestTests(unittest.TestCase):
    def test_pypi_typo(self):
        self.assertEqual(suggest("reqeusts", "pypi"), ["requests"])
        self.assertEqual(suggest("flaask", "pypi"), ["flask"])

    def test_npm_typo(self):
        self.assertEqual(suggest("loadsh", "npm"), ["lodash"])
        self.assertEqual(suggest("expres", "npm"), ["express"])

    def test_scoped_npm_typo(self):
        self.assertEqual(suggest("@types/nod", "npm"), ["@types/node"])

    def test_a_scoped_popular_name_is_not_suggested_for_a_plain_name(self):
        self.assertEqual(suggest("reactt", "npm"), ["react"])

    def test_nothing_close_enough(self):
        for name in ("zzzzzzzz", "ai-hallucinated-ui-kit", "imaginary-js-pkg"):
            self.assertEqual(suggest(name, "npm"), [], name)

    def test_very_short_names_are_never_guessed(self):
        self.assertEqual(suggest("pg-s", "pypi"), [])
        self.assertEqual(suggest("xy", "npm"), [])

    def test_a_real_package_is_never_its_own_suggestion(self):
        self.assertNotIn("requests", suggest("requests", "pypi"))
        self.assertNotIn("react", suggest("react", "npm"))

    def test_unknown_ecosystem_is_quiet(self):
        self.assertEqual(suggest("requests", "docker"), [])

    def test_two_suggestions_at_most(self):
        names = similar_names("sass", "npm", limit=5)
        self.assertLessEqual(len(names), 5)
        self.assertLessEqual(len(suggest("reqeusts", "pypi", limit=2)), 2)

    def test_results_are_nearest_first(self):
        scored = similar_names("lodash", "npm", limit=3)
        self.assertEqual([distance for distance, _name in scored], sorted(distance for distance, _name in scored))


class DataTests(unittest.TestCase):
    def test_lists_are_large_enough_and_clean(self):
        self.assertGreaterEqual(len(POPULAR_PYPI), 100)
        self.assertGreaterEqual(len(POPULAR_NPM), 100)
        for ecosystem, table in POPULAR.items():
            self.assertEqual(len(table), len(set(table)), ecosystem)
            for name in table:
                self.assertEqual(name, name.lower(), name)
                self.assertEqual(name, name.strip(), name)

    def test_lookups_are_case_insensitive(self):
        self.assertEqual(suggest("Reqeusts", "PyPI"), ["requests"])


class MessageTests(unittest.TestCase):
    def test_english(self):
        self.assertEqual(suggestion_message("en", ["requests"]), "Hint: did you mean “requests”?")

    def test_korean(self):
        self.assertEqual(suggestion_message("ko", ["requests"]), "혹시 “requests” 오타 아니에요?")

    def test_two_names(self):
        self.assertEqual(suggestion_message("en", ["a", "b"]), "Hint: did you mean “a” or “b”?")
        self.assertEqual(suggestion_message("ko", ["a", "b"]), "혹시 “a” 또는 “b” 오타 아니에요?")


if __name__ == "__main__":
    unittest.main()
