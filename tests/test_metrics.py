import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd
import requests

from repo_analyzer import cli, collector, metrics, visualize

from helpers import make_repo
from test_crawler import HTML, FakeResp, _item


class TestMetrics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.repo = make_repo()
        cls.commits = collector.collect_commits(cls.repo)
        cls.cdf = metrics.merge_aliases(metrics.commits_frame(cls.commits))
        cls.fdf = metrics.files_frame(cls.commits, cls.cdf)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_alias_merge(self):
        # "Bob" 与 "bob"(BOB@example.com) 归并为同一人
        self.assertEqual(self.cdf["author"].nunique(), 2)

    def test_overview(self):
        s = metrics.overview(self.cdf, self.fdf)
        self.assertEqual(s["提交总数"], 5)
        self.assertEqual(s["合并提交数"], 1)
        self.assertEqual(s["贡献者数"], 2)
        self.assertEqual(s["修复类提交占比"], 0.25)

    def test_yearly(self):
        y = metrics.yearly_activity(self.cdf)
        self.assertEqual(y.loc[2021, "commits"], 3)
        self.assertEqual(y.loc[2021, "merges"], 1)
        self.assertEqual(y["new_authors"].sum(), 2)

    def test_tables(self):
        self.assertEqual(metrics.top_authors(self.cdf).iloc[0]["commits"], 2)
        curve = metrics.contribution_curve(self.cdf)
        self.assertAlmostEqual(curve.iloc[-1], 1.0)
        self.assertIn("fix", metrics.category_by_year(self.cdf).columns)
        hot = metrics.module_hotspots(self.fdf)
        self.assertEqual(hot.loc["models", "fix_commits"], 1)
        src = metrics.file_hotspots(self.fdf)
        self.assertNotIn("tests", src.index)
        co = metrics.cochange_matrix(self.fdf, ["models", "tests"])
        self.assertEqual(co.loc["models", "tests"], 1)
        self.assertEqual(metrics.weekday_hour(self.cdf).shape, (7, 24))
        self.assertEqual(int(metrics.monthly_commits(self.cdf).sum()), 4)
        self.assertIn("mean", metrics.commit_size_stats(self.cdf).columns)

    def test_empty(self):
        self.assertTrue(metrics.commits_frame([]).empty)
        self.assertTrue(metrics.releases_frame([]).empty)
        self.assertTrue(metrics.issues_frame([]).empty)
        self.assertIsNone(metrics.issue_stats(None))
        self.assertTrue(metrics.merge_aliases(pd.DataFrame()).empty)

    def test_releases_and_issues(self):
        rel = metrics.releases_frame([{"version": "2.0.0", "date": "2020-01-01", "n_bugfix": 1},
                                      {"version": "2.1.0", "date": "2020-03-01", "n_bugfix": 0},
                                      {"version": "2.1.1", "date": "2020-03-11", "n_bugfix": 2}])
        self.assertEqual(rel["kind"].tolist(), ["major", "minor", "patch"])
        self.assertEqual(rel["days_since_prev"].iloc[2], 10)
        from repo_analyzer.crawler import _issue_row
        idf = metrics.issues_frame([_issue_row(_item(1)), _issue_row(_item(2, pr=True))])
        st = metrics.issue_stats(idf)
        self.assertEqual(st.loc["Issue", "关闭耗时中位数(天)"], 2.0)
        self.assertEqual(metrics.issue_yearly(idf).loc[2024, "bug_like"], 1)


class TestPipeline(unittest.TestCase):
    """端到端：在临时仓库上跑完整流程，检查输出文件。"""

    def test_run(self):
        tmp, repo = make_repo()
        (repo / "HISTORY.md").write_text("", encoding="utf-8")
        with tempfile.TemporaryDirectory() as out, \
                mock.patch("repo_analyzer.crawler.requests.get",
                           side_effect=[FakeResp(text=HTML), FakeResp(payload=[_item(1), _item(2, True)]),
                                        FakeResp(payload=[])]), \
                mock.patch("repo_analyzer.crawler.time.sleep"):
            summary = cli.run(repo, Path(out))
            self.assertEqual(summary["提交总数"], 5)
            self.assertEqual(summary["发布版本数"], 2)
            figs = list((Path(out) / "figures").glob("*.png"))
            self.assertGreaterEqual(len(figs), 10)
            self.assertTrue((Path(out) / "data" / "issue_stats.csv").exists())
        tmp.cleanup()

    def test_main_skip_issues(self):
        tmp, repo = make_repo()
        with tempfile.TemporaryDirectory() as out, \
                mock.patch("repo_analyzer.crawler.requests.get", side_effect=requests.ConnectionError("offline")):
            # 发布历史获取失败且无 HISTORY.md -> 不画发布图，仍能完成
            cli.main(["--repo", str(repo), "--out", out, "--skip-issues"])
            self.assertTrue((Path(out) / "summary.json").exists())
        tmp.cleanup()

    def test_issue_failure_tolerated(self):
        tmp, repo = make_repo()
        with tempfile.TemporaryDirectory() as out, \
                mock.patch("repo_analyzer.crawler.fetch_release_history", return_value=([], "none")), \
                mock.patch("repo_analyzer.crawler.fetch_issues", side_effect=RuntimeError("boom")):
            summary = cli.run(repo, Path(out))
            self.assertEqual(summary["issue/PR 样本数"], 0)
        tmp.cleanup()


class TestGraphviz(unittest.TestCase):
    def test_dot_fallback(self):
        import graphviz
        mat = pd.DataFrame([[5, 3], [3, 4]], index=["a", "b"], columns=["a", "b"])
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(graphviz.Graph, "render", side_effect=graphviz.ExecutableNotFound(["dot"])):
            p = visualize.cochange_graph(mat, Path(d), min_weight=1)
            self.assertEqual(p.suffix, ".dot")
            self.assertIn("a -- b", p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
