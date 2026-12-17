import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

from repo_analyzer import crawler

HTML = """
<html><body>
<section id="release-history"><h1>Release History</h1>
<section id="v2-1-0"><h2>2.1.0 (2024-05-20)<a class="headerlink">¶</a></h2>
  <p><strong>Improvements</strong></p>
  <ul><li>New thing (#100)</li><li>Other thing</li></ul>
  <p><strong>Bugfixes</strong></p>
  <ul><li>Fixed A (#101)</li><li>Fixed B (#102)</li><li>Fixed C</li></ul>
</section>
<section id="v2-0-1"><h2>2.0.1 (2024-01-02)</h2>
  <ul><li>Only change</li></ul>
</section>
<section><h2>Not a version</h2></section>
</section></body></html>
"""

MD = """Release History
===============

dev
---

- placeholder

2.1.0 (2024-05-20)
------------------

**Bugfixes**
- Fixed A (#101)
- Fixed B
  continued line (#102)

**Improvements**
- New thing

2.0.1 (2024-01-02)
------------------
- Only change
"""


class FakeResp:
    def __init__(self, status=200, text="", payload=None, next_url=None):
        self.status_code, self.text, self._payload = status, text, payload
        self.links = {"next": {"url": next_url}} if next_url else {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self._payload


class TestReleaseParsing(unittest.TestCase):
    def test_html(self):
        rels = crawler.parse_release_html(HTML)
        self.assertEqual([r.version for r in rels], ["2.1.0", "2.0.1"])
        self.assertEqual(rels[0].sections, {"Improvements": 2, "Bugfixes": 3})
        self.assertEqual(rels[0].n_bugfix, 3)
        self.assertEqual(rels[0].n_items, 5)
        self.assertEqual(rels[0].issue_refs, [100, 101, 102])
        self.assertEqual(rels[1].sections, {"General": 1})

    def test_markdown(self):
        rels = crawler.parse_history_md(MD)
        self.assertEqual([r.version for r in rels], ["2.1.0", "2.0.1"])
        self.assertEqual(rels[0].sections, {"Bugfixes": 2, "Improvements": 1})
        self.assertEqual(rels[0].issue_refs, [101, 102])
        rows = crawler.releases_to_rows(rels)
        self.assertEqual(rows[0]["n_bugfix"], 2)
        self.assertEqual(json.loads(rows[0]["sections"])["Bugfixes"], 2)

    def test_fetch_web(self):
        with mock.patch("repo_analyzer.crawler.requests.get", return_value=FakeResp(text=HTML)):
            rels, src = crawler.fetch_release_history()
        self.assertEqual(src, "web")
        self.assertEqual(len(rels), 2)

    def test_fetch_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "HISTORY.md"
            p.write_text(MD, encoding="utf-8")
            with mock.patch("repo_analyzer.crawler.requests.get", side_effect=requests.ConnectionError):
                rels, src = crawler.fetch_release_history(p)
                self.assertEqual(src, "HISTORY.md")
                self.assertEqual(len(rels), 2)
                self.assertEqual(crawler.fetch_release_history(Path(d) / "none.md"), ([], "none"))


def _item(n, pr=False):
    d = {"number": n, "title": f"Bug {n}", "state": "closed", "labels": [{"name": "Bug"}],
         "created_at": "2024-01-01T00:00:00Z", "closed_at": "2024-01-03T00:00:00Z",
         "comments": 1, "user": {"login": "u"}}
    if pr:
        d["pull_request"] = {}
    return d


class TestIssues(unittest.TestCase):
    def test_paging_and_cache(self):
        pages = [
            FakeResp(payload=[_item(2), _item(1, pr=True)], next_url="https://api.github.com/next?page=2"),
            FakeResp(payload=[]),
        ]
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d) / "sub" / "issues.json"
            with mock.patch("repo_analyzer.crawler.requests.get", side_effect=pages) as g:
                rows = crawler.fetch_issues(cache=cache, sleep=0, token="t")
                self.assertIn("Authorization", g.call_args.kwargs["headers"])
            self.assertEqual([r["number"] for r in rows], [2, 1])
            self.assertTrue(rows[1]["is_pr"])
            self.assertEqual(rows[0]["labels"], ["Bug"])
            # 第二次直接读缓存，不发请求
            with mock.patch("repo_analyzer.crawler.requests.get", side_effect=AssertionError):
                self.assertEqual(len(crawler.fetch_issues(cache=cache)), 2)

    def test_rate_limit_stops(self):
        pages = [
            FakeResp(payload=[_item(3)], next_url="https://api.github.com/next?page=2"),
            FakeResp(status=403),
        ]
        with mock.patch("repo_analyzer.crawler.requests.get", side_effect=pages):
            rows = crawler.fetch_issues(sleep=0, max_pages=5)
        self.assertEqual(len(rows), 1)


if __name__ == "__main__":
    unittest.main()
