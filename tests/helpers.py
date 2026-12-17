"""测试辅助：在临时目录中构造一个小型 git 仓库，供采集 / 分析模块测试使用。"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


def _git(repo: Path, *args: str, env=None) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def make_repo() -> tuple[tempfile.TemporaryDirectory, Path]:
    """创建包含 5 次提交（含一次合并、一次重命名）的仓库。"""
    tmp = tempfile.TemporaryDirectory()
    repo = Path(tmp.name)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "Alice")
    _git(repo, "config", "user.email", "alice@example.com")
    _git(repo, "config", "commit.gpgsign", "false")

    def commit(msg: str, files: dict, author=("Alice", "alice@example.com"), date="2020-01-01T10:00:00+08:00"):
        for name, content in files.items():
            p = repo / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            _git(repo, "add", name)
        env = {**os.environ, "GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1],
               "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
        _git(repo, "commit", "-q", "-m", msg, env=env)

    commit("Initial commit", {"requests/models.py": "a\nb\n", "README.md": "hi\n"})
    commit("Add session support", {"requests/sessions.py": "x\ny\nz\n"},
           author=("Bob", "bob@example.com"), date="2021-03-02T23:30:00+00:00")
    _git(repo, "checkout", "-q", "-b", "feature")
    commit("Fix crash in models (#12)", {"requests/models.py": "a\nc\n", "tests/test_models.py": "t\n"},
           date="2021-06-05T09:00:00+08:00")
    _git(repo, "checkout", "-q", "main")
    commit("Update docs", {"docs/index.rst": "doc\n"}, author=("bob", "BOB@example.com"),
           date="2021-06-06T09:00:00+08:00")
    env = {**os.environ, "GIT_AUTHOR_DATE": "2021-06-07T09:00:00+08:00",
           "GIT_COMMITTER_DATE": "2021-06-07T09:00:00+08:00"}
    _git(repo, "merge", "-q", "--no-ff", "feature", "-m", "Merge branch 'feature'", env=env)
    _git(repo, "tag", "v1.0.0")
    return tmp, repo
