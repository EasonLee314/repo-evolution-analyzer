"""Git 历史采集模块。

通过 ``subprocess`` 调用 ``git log`` / ``git cat-file``，把提交历史解析成结构化数据。
这里不依赖 GitPython 等第三方库，只用课上讲过的 git 命令。
"""
from __future__ import annotations

import csv
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional

import icontract

# 每条提交以 RS（\x1e）开头，字段之间用 US（\x1f）分隔，避免与提交信息中的字符冲突
RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"
LOG_FORMAT = FIELD_SEP.join(["%H", "%P", "%an", "%ae", "%aI", "%cI", "%s"])


@dataclass
class FileChange:
    path: str
    added: int
    deleted: int


@dataclass
class Commit:
    sha: str
    parents: List[str]
    author: str
    email: str
    author_date: datetime
    commit_date: datetime
    subject: str
    files: List[FileChange] = field(default_factory=list)

    @property
    def is_merge(self) -> bool:
        return len(self.parents) > 1

    @property
    def lines_added(self) -> int:
        return sum(f.added for f in self.files)

    @property
    def lines_deleted(self) -> int:
        return sum(f.deleted for f in self.files)


class GitError(RuntimeError):
    """git 命令执行失败。"""


def run_git(repo: Path | str, *args: str) -> str:
    """在 ``repo`` 目录下执行 git 命令并返回标准输出（UTF-8 解码）。"""
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)} 失败: {result.stderr.strip()}")
    return result.stdout


def _parse_numstat_line(line: str) -> Optional[FileChange]:
    parts = line.split("\t")
    if len(parts) != 3:
        return None
    added, deleted, path = parts
    # 二进制文件的 numstat 为 "-"
    a = int(added) if added.isdigit() else 0
    d = int(deleted) if deleted.isdigit() else 0
    # 处理重命名 "old => new" 以及 "dir/{old => new}/file"
    if "=>" in path:
        if "{" in path and "}" in path:
            pre, rest = path.split("{", 1)
            mid, post = rest.split("}", 1)
            new = mid.split("=>")[1].strip()
            path = (pre + new + post).replace("//", "/")
        else:
            path = path.split("=>")[1].strip()
    return FileChange(path=path, added=a, deleted=d)


def _parse_date(text: str) -> datetime:
    """解析 ISO 8601 日期。历史上部分提交的时区字段异常（如 ``+518:00``），此时按 UTC 处理。"""
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return datetime.fromisoformat(text[:19]).replace(tzinfo=timezone.utc)


@icontract.ensure(lambda result: all(c.sha for c in result))
def parse_log(raw: str) -> List[Commit]:
    """解析 ``git log --format=... --numstat`` 的原始输出。"""
    commits: List[Commit] = []
    for record in raw.split(RECORD_SEP):
        record = record.strip("\n")
        if not record.strip():
            continue
        header, _, body = record.partition("\n")
        fields = header.split(FIELD_SEP)
        if len(fields) != 7:
            continue
        sha, parents, an, ae, ad, cd, subject = fields
        commit = Commit(
            sha=sha,
            parents=parents.split() if parents else [],
            author=an,
            email=ae.lower(),
            author_date=_parse_date(ad),
            commit_date=_parse_date(cd),
            subject=subject,
        )
        for line in body.splitlines():
            fc = _parse_numstat_line(line.strip()) if line.strip() else None
            if fc:
                commit.files.append(fc)
        commits.append(commit)
    return commits


def collect_commits(repo: Path | str, rev: str = "HEAD", all_refs: bool = False) -> List[Commit]:
    """采集仓库的全部提交（含每次提交的文件增删行数）。"""
    args = ["log", f"--format={RECORD_SEP}{LOG_FORMAT}", "--numstat", "--no-renames"]
    args += ["--all"] if all_refs else [rev]
    return parse_log(run_git(repo, *args))


def cat_object(repo: Path | str, sha: str) -> str:
    """``git cat-file -p``：查看 Git 对象的原始内容（课上用来理解对象模型）。"""
    return run_git(repo, "cat-file", "-p", sha)


def object_type(repo: Path | str, sha: str) -> str:
    return run_git(repo, "cat-file", "-t", sha).strip()


def list_tags(repo: Path | str) -> List[tuple[str, datetime]]:
    """返回 (tag, 创建日期) 列表，按时间排序。"""
    out = run_git(repo, "for-each-ref", "--sort=creatordate",
                  "--format=%(refname:short)\x1f%(creatordate:iso-strict)", "refs/tags")
    tags = []
    for line in out.splitlines():
        if FIELD_SEP in line:
            name, date = line.split(FIELD_SEP)
            if date:
                tags.append((name, datetime.fromisoformat(date)))
    return tags


def commits_to_rows(commits: Iterable[Commit]) -> List[dict]:
    rows = []
    for c in commits:
        rows.append({
            "sha": c.sha,
            "author": c.author,
            "email": c.email,
            "author_date": c.author_date.isoformat(),
            "commit_date": c.commit_date.isoformat(),
            "subject": c.subject,
            "is_merge": c.is_merge,
            "n_files": len(c.files),
            "lines_added": c.lines_added,
            "lines_deleted": c.lines_deleted,
        })
    return rows


def file_rows(commits: Iterable[Commit]) -> List[dict]:
    return [{"sha": c.sha, **asdict(f)} for c in commits for f in c.files]


def save_csv(rows: List[dict], path: Path | str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
