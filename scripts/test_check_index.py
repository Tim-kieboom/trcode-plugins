#!/usr/bin/env python3
"""Tests of the bundle check of check_index.py: python3 scripts/test_check_index.py"""

import json
import unittest
from pathlib import Path

import check_index

PLUGINS = [{"id": name} for name in ("go-syntax", "go-debug", "test-ui")]


def found(*bundles, plugins=PLUGINS):
    return check_index.bundle_problems({"plugins": plugins, "bundles": list(bundles)})


def bundle(**given):
    base = {"id": "go", "name": "Go bundle", "members": ["go-syntax", "go-debug"]}
    base.update(given)
    return base


class Bundles(unittest.TestCase):
    def test_an_index_with_no_bundles_is_fine(self):
        self.assertEqual(check_index.bundle_problems({"plugins": PLUGINS}), [])

    def test_a_bundle_of_plugins_of_the_index_is_fine(self):
        self.assertEqual(found(bundle(description="Go")), [])

    def test_a_member_that_is_no_plugin_is_named(self):
        said = found(bundle(members=["go-syntax", "nothing"]))
        self.assertEqual(len(said), 1)
        self.assertIn("`nothing`", said[0])

    def test_one_member_is_not_a_bundle(self):
        self.assertIn("two or more", found(bundle(members=["go-syntax"]))[0])

    def test_a_member_listed_twice_is_not_two_members(self):
        said = found(bundle(members=["go-syntax", "go-syntax"]))
        self.assertTrue(any("twice" in line for line in said), said)
        self.assertTrue(any("two or more" in line for line in said), said)

    def test_a_bundle_cannot_take_the_id_of_a_plugin(self):
        self.assertIn("id of a plugin", found(bundle(id="test-ui"))[0])

    def test_two_bundles_cannot_share_an_id(self):
        self.assertIn("twice", found(bundle(), bundle())[0])

    def test_a_bundle_needs_an_id_a_name_and_a_list(self):
        self.assertEqual(len(found({"members": ["go-syntax", "go-debug"]})), 2)  # no id, no name
        self.assertEqual(len(found(bundle(name=""))), 1)
        self.assertIn("members", found(bundle(members="go-syntax"))[0])

    def test_bundles_that_are_not_a_list_are_refused(self):
        self.assertEqual(
            check_index.bundle_problems({"plugins": PLUGINS, "bundles": {}}),
            ["`bundles` is not a list"],
        )

    def test_the_index_of_this_repository_is_fine(self):
        text = (Path(__file__).resolve().parent.parent / "index.json").read_text(encoding="utf-8")
        self.assertEqual(check_index.bundle_problems(json.loads(text)), [])


def tagged(**ids):
    return [{"id": name, "tags": tags} for name, tags in ids.items()]


class Languages(unittest.TestCase):
    def found(self, plugins, *bundles):
        return check_index.languages_without_a_bundle({"plugins": plugins, "bundles": list(bundles)})

    def test_a_language_with_one_plugin_needs_no_bundle(self):
        self.assertEqual(self.found(tagged(zig=["syntax", "zig"])), [])

    def test_a_language_with_two_plugins_needs_a_bundle_that_has_both(self):
        plugins = tagged(**{"py-syntax": ["syntax", "python"], "py-debug": ["debugger", "python"]})
        said = self.found(plugins)
        self.assertEqual(len(said), 1)
        self.assertIn("language python", said[0])
        both = {"id": "python", "name": "P", "members": ["py-syntax", "py-debug"]}
        self.assertEqual(self.found(plugins, both), [])
        one = {"id": "python", "name": "P", "members": ["py-syntax", "other"]}
        self.assertEqual(len(self.found(plugins, one)), 1)

    def test_the_tester_of_the_pane_belongs_to_a_language_that_has_a_test_adapter(self):
        plugins = tagged(**{"ui": ["test"], "rs-adapter": ["test", "rust"]})
        self.assertEqual(len(self.found(plugins)), 1)
        bundle = {"id": "rust", "name": "R", "members": ["rs-adapter", "ui"]}
        self.assertEqual(self.found(plugins, bundle), [])

    def test_the_tester_alone_is_no_language(self):
        self.assertEqual(self.found(tagged(ui=["test"], other=["git"])), [])

    def test_a_plugin_for_two_languages_counts_for_each(self):
        plugins = tagged(**{"c-syntax": ["syntax", "c", "c++"], "cpp-debug": ["debugger", "c++"]})
        said = self.found(plugins)
        self.assertEqual(len(said), 1)
        self.assertIn("language c++", said[0])

    def test_a_bundle_that_is_missing_makes_the_whole_check_say_so(self):
        index = {"plugins": tagged(a=["syntax", "go"], b=["debugger", "go"]), "bundles": []}
        self.assertEqual(len(check_index.bundle_problems(index)), 1)


if __name__ == "__main__":
    unittest.main()
