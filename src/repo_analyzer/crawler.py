"""数据爬取模块。

1. ``fetch_release_history``：用 requests + BeautifulSoup 爬取 Requests 官方文档中的
   "Release History" 页面，解析每个版本的发布日期、Bugfixes / Improvements 等条目数；
   网络不可用时回退到仓库中的 ``HISTORY.md``。
2. ``fetch_issues``：调用 GitHub REST API 获取 issue 列表（含打开/关闭时间、标签），
   用于分析 bug 报告的处理时长。结果缓存到本地 JSON，避免重复请求。
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup

RELEASE_URL = "https://requests.readthedocs.io/en/latest/community/updates/"
ISSUES_API = "https://api.github.com/repos/{repo}/issues"
_VERSION_RE = re.compile(r"^v?(\d+\.\d+(?:\.\d+)?)\s*\((\d{4}-\d{2}-\d{2})\)")
HEADERS = {"User-Agent": "repo-evolution-analyzer (course project)"}


@dataclass
class Release:
    version: str
    date: str
    sections: Dict[str, int] = field(default_factory=dict)  # 小节名 -> 条目数
    issue_refs: List[int] = field(default_factory=list)

    @property
    def n_bugfix(self) -> int:
        return sum(v for k, v in self.sections.items() if "bug" in k.lower() or "fix" in k.lower())

    @property
    def n_items(self) -> int:
        return sum(self.sections.values())


# ---------------------------------------------------------------- 发布历史
def parse_release_html(html: str) -> List[Release]:
    """解析 Sphinx 生成的 Release History 页面。

    结构为：每个版本是一个 ``<section>``，标题形如 ``2.32.0 (2024-05-20)``，
    小节名用 ``<p><strong>Bugfixes</strong></p>`` 表示，后面紧跟 ``<ul>`` 条目列表。
    """
    soup = BeautifulSoup(html, "html.parser")
    releases: List[Release] = []
    for heading in soup.find_all(["h2", "h3"]):
        title = heading.get_text(" ", strip=True).rstrip("¶").strip()
        m = _VERSION_RE.match(title)
        if not m:
            continue
        rel = Release(version=m.group(1), date=m.group(2))
        container = heading.find_parent("section") or heading.parent
        current = "General"
        for node in container.find_all(["p", "ul"], recursive=False):
            if node.name == "p" and node.find("strong") and len(node.get_text(strip=True)) < 40:
                current = node.get_text(strip=True).rstrip(":")
            elif node.name == "ul":
                items = node.find_all("li", recursive=False)
                rel.sections[current] = rel.sections.get(current, 0) + len(items)
        text = container.get_text(" ")
        rel.issue_refs = sorted({int(x) for x in re.findall(r"#(\d+)", text)})
        releases.append(rel)
    return releases


def parse_history_md(text: str) -> List[Release]:
    """解析仓库根目录的 HISTORY.md（离线回退方案）。"""
    releases: List[Release] = []
    current: Optional[Release] = None
    section = "General"
    lines = text.splitlines()
    for i, line in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        m = _VERSION_RE.match(line.strip())
        if m and set(nxt.strip()) <= {"-", "="} and nxt.strip():
            current = Release(version=m.group(1), date=m.group(2))
            releases.append(current)
            section = "General"
            continue
        if current is None:
            continue
        s = line.strip()
        bold = re.fullmatch(r"\*\*(.+?)\*\*:?", s)
        if bold:
            section = bold.group(1).rstrip(":")
        elif re.match(r"^[-*]\s+", s):
            current.sections[section] = current.sections.get(section, 0) + 1
        for ref in re.findall(r"#(\d+)", s):
            if int(ref) not in current.issue_refs:
                current.issue_refs.append(int(ref))
    return releases


def fetch_release_history(local_history: Optional[Path] = None, timeout: float = 15.0) -> tuple[List[Release], str]:
    """返回 (发布列表, 数据来源)。优先在线爬取，失败时用本地 HISTORY.md。"""
    try:
        resp = requests.get(RELEASE_URL, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        releases = parse_release_html(resp.text)
        if releases:
            return releases, "web"
    except requests.RequestException:
        pass
    if local_history and Path(local_history).exists():
        return parse_history_md(Path(local_history).read_text(encoding="utf-8")), "HISTORY.md"
    return [], "none"


def releases_to_rows(releases: List[Release]) -> List[dict]:
    return [{
        "version": r.version,
        "date": r.date,
        "n_items": r.n_items,
        "n_bugfix": r.n_bugfix,
        "n_issue_refs": len(r.issue_refs),
        "sections": json.dumps(r.sections, ensure_ascii=False),
    } for r in releases]


# ---------------------------------------------------------------- Issues
def _issue_row(item: dict) -> dict:
    return {
        "number": item["number"],
        "title": item["title"],
        "state": item["state"],
        "is_pr": "pull_request" in item,
        "labels": [lb["name"] for lb in item.get("labels", [])],
        "created_at": item["created_at"],
        "closed_at": item.get("closed_at"),
        "comments": item.get("comments", 0),
        "user": (item.get("user") or {}).get("login"),
    }


def fetch_issues(repo: str = "psf/requests", cache: Optional[Path] = None, max_pages: int = 50,
                 token: Optional[str] = None, sleep: float = 0.5) -> List[dict]:
    """分页获取 issue / PR（state=all）。

    未设置 ``GITHUB_TOKEN`` 时 GitHub 限制每小时 60 次请求，所以默认最多 50 页（5000 条），
    并把结果缓存起来；缓存存在时直接读取缓存。
    """
    if cache and Path(cache).exists():
        return json.loads(Path(cache).read_text(encoding="utf-8"))
    token = token or os.environ.get("GITHUB_TOKEN")
    headers = {**HEADERS, "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    rows: List[dict] = []
    url: Optional[str] = ISSUES_API.format(repo=repo)
    params: Optional[dict] = {"state": "all", "per_page": 100, "sort": "created", "direction": "desc"}
    for _ in range(max_pages):
        resp = requests.get(url, headers=headers, timeout=30, params=params)
        # 403/429：速率限制；422：GitHub 拒绝过深的分页。保留已获取的数据
        if resp.status_code in (403, 422, 429):
            break
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        rows.extend(_issue_row(x) for x in batch)
        # 按响应头 Link 中的 next 链接翻页（GitHub 推荐的游标分页方式）
        url = (getattr(resp, "links", None) or {}).get("next", {}).get("url")
        params = None  # next 链接已包含全部查询参数
        if not url:
            break
        time.sleep(sleep)
    if cache:
        Path(cache).parent.mkdir(parents=True, exist_ok=True)
        Path(cache).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return rows
