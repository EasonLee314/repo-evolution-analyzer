import unittest

import icontract

from repo_analyzer.classify import (CATEGORIES, bus_factor, classify_message, extract_issue_refs,
                                    is_bugfix, module_of, top_share)


class TestClassify(unittest.TestCase):
    def test_categories(self):
        cases = {
            "Merge pull request #123 from foo/bar": "merge",
            "v2.31.0": "release",
            "Bump version to 2.0": "release",
            "Fix crash when headers is None": "fix",
            "Resolve issue with proxies": "fix",
            "Update README": "docs",
            "fix typo": "fix",
            "Add tests for cookies": "test",
            "Run flake8 in CI": "ci",
            "Refactor adapters": "refactor",
            "Add support for SOCKS proxies": "feature",
            "Hello world": "other",
            "": "other",
            "   ": "other",
        }
        for subject, expected in cases.items():
            with self.subTest(subject=subject):
                self.assertEqual(classify_message(subject), expected)

    def test_result_always_valid(self):
        for s in ["", "x", "Merge", "### !!!", "修复 bug"]:
            self.assertIn(classify_message(s), CATEGORIES)

    def test_is_bugfix(self):
        self.assertTrue(is_bugfix("Fixed regression in redirects"))
        self.assertFalse(is_bugfix("Add new API"))

    def test_issue_refs(self):
        self.assertEqual(extract_issue_refs("Fix #12 and #3, see #12 / gh-45"), [12, 3, 45])
        self.assertEqual(extract_issue_refs("no refs"), [])
        self.assertEqual(extract_issue_refs("#0"), [])

    def test_module_of(self):
        self.assertEqual(module_of("requests/models.py"), "models")
        self.assertEqual(module_of("src/requests/models.py"), "models")
        self.assertEqual(module_of("requests/packages/urllib3/x.py"), "packages(vendored)")
        self.assertEqual(module_of("tests/test_utils.py"), "tests")
        self.assertEqual(module_of("setup.py"), "(root)")
        self.assertEqual(module_of("docs\\api.rst"), "docs")
        self.assertEqual(module_of("/"), "(root)")
        self.assertEqual(module_of("src"), "(root)")

    def test_module_of_contract(self):
        with self.assertRaises(icontract.ViolationError):
            module_of("")

    def test_top_share(self):
        self.assertAlmostEqual(top_share([90, 5, 3, 1, 1, 0, 0, 0, 0, 0]), 0.9)
        self.assertEqual(top_share([]), 0.0)
        self.assertEqual(top_share([0, 0]), 0.0)
        with self.assertRaises(icontract.ViolationError):
            top_share([-1, 2])
        with self.assertRaises(icontract.ViolationError):
            top_share([1, 2], fraction=float("inf"))
        with self.assertRaises(icontract.ViolationError):
            top_share([1, 2], fraction=0.0)

    def test_bus_factor(self):
        self.assertEqual(bus_factor([60, 20, 20]), 1)
        self.assertEqual(bus_factor([30, 30, 40]), 2)
        self.assertEqual(bus_factor([]), 0)
        self.assertEqual(bus_factor([1, 1], threshold=1.0), 2)
        with self.assertRaises(icontract.ViolationError):
            bus_factor([1, 1], threshold=1.5)


if __name__ == "__main__":
    unittest.main()
