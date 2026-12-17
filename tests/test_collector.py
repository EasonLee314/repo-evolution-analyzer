import unittest

from repo_analyzer import collector
from repo_analyzer.collector import FIELD_SEP, RECORD_SEP, _parse_date, _parse_numstat_line, parse_log

from helpers import make_repo


class TestParsing(unittest.TestCase):
    def test_numstat_variants(self):
        self.assertEqual(_parse_numstat_line("3\t1\ta.py").added, 3)
        binary = _parse_numstat_line("-\t-\timg.png")
        self.assertEqual((binary.added, binary.deleted), (0, 0))
        self.assertEqual(_parse_numstat_line("1\t1\tsrc/{old => new}/f.py").path, "src/new/f.py")
        self.assertEqual(_parse_numstat_line("1\t1\told.py => new.py").path, "new.py")
        self.assertIsNone(_parse_numstat_line("garbage"))

    def test_bad_timezone(self):
        d = _parse_date("2011-09-08T02:38:50+518:00")
        self.assertEqual((d.hour, d.utcoffset().total_seconds()), (2, 0))
        self.assertEqual(_parse_date("2020-01-01T08:00:00+08:00").utcoffset().total_seconds(), 8 * 3600)

    def test_parse_log_skips_bad_records(self):
        good = FIELD_SEP.join(["abc", "", "A", "a@x", "2020-01-01T00:00:00+00:00",
                               "2020-01-01T00:00:00+00:00", "msg"])
        raw = f"{RECORD_SEP}{good}\n\n2\t0\tf.py\n{RECORD_SEP}broken\n{RECORD_SEP}\n"
        commits = parse_log(raw)
        self.assertEqual(len(commits), 1)
        self.assertEqual(commits[0].lines_added, 2)
        self.assertFalse(commits[0].is_merge)


class TestCollector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.repo = make_repo()
        cls.commits = collector.collect_commits(cls.repo)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_counts(self):
        self.assertEqual(len(self.commits), 5)
        self.assertEqual(sum(c.is_merge for c in self.commits), 1)

    def test_fields(self):
        fix = next(c for c in self.commits if c.subject.startswith("Fix"))
        self.assertEqual({f.path for f in fix.files}, {"requests/models.py", "tests/test_models.py"})
        self.assertEqual(fix.lines_added, 2)
        self.assertEqual(fix.lines_deleted, 1)
        bob = next(c for c in self.commits if c.subject == "Update docs")
        self.assertEqual(bob.email, "bob@example.com")  # 邮箱统一小写

    def test_all_refs(self):
        self.assertEqual(len(collector.collect_commits(self.repo, all_refs=True)), 5)

    def test_cat_file(self):
        head = collector.run_git(self.repo, "rev-parse", "HEAD").strip()
        self.assertEqual(collector.object_type(self.repo, head), "commit")
        body = collector.cat_object(self.repo, head)
        self.assertIn("tree ", body)
        self.assertEqual(body.count("parent "), 2)

    def test_tags(self):
        tags = collector.list_tags(self.repo)
        self.assertEqual([t for t, _ in tags], ["v1.0.0"])

    def test_bad_repo(self):
        with self.assertRaises(collector.GitError):
            collector.run_git(self.repo, "no-such-command")

    def test_rows_and_csv(self):
        rows = collector.commits_to_rows(self.commits)
        self.assertEqual(len(rows), 5)
        self.assertGreater(len(collector.file_rows(self.commits)), 0)
        out = self.repo / "out" / "c.csv"
        collector.save_csv(rows, out)
        self.assertTrue(out.read_text(encoding="utf-8-sig").startswith("sha,"))
        empty = self.repo / "out" / "e.csv"
        collector.save_csv([], empty)
        self.assertEqual(empty.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
